"""Build the read-only Pages site exclusively from a fresh course fixture."""
import os
import shutil
import sys
import tempfile
import uuid
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import create_app
from scripts.db_setup import run_sql_files, ensure_demo_files
import psycopg
from psycopg import sql

OUT = ROOT / "public"
PAGES = {
    "/batches/1/compare/2": "index.html",
    "/papers/1": "paper.html",
    "/batches/1": "round-1.html",
    "/batches/2": "round-2.html",
    "/trace/1": "r1.html",
    "/trace/2": "r2.html",
    "/access/browse": "files.html",
}
NAV = [("index.html","修订记录"),("paper.html","论文档案"),("r2.html","实验追溯"),("files.html","共享材料")]


def build(client, db):
    links = dict(PAGES)
    links["/batches/2/compare/1"] = "index.html"
    links["/experiments/1"] = "r2.html"
    links["/trace"] = "r2.html"
    for family, table, column in [("materials","material_version","material_version_id"),
                                   ("manuscripts","paper_version","paper_version_id")]:
        for key, path in db.execute(f"""SELECT v.{column}, f.storage_key FROM {table} v
            JOIN file_object f USING(file_id) WHERE f.storage_key LIKE 'demo/p1/%'"""):
            route = f"/{family}/{key}"
            links[route + "/download"] = "files/" + Path(path).name
            if family == "materials":
                PAGES[route] = links[route] = f"material-{key}.html"
    OUT.mkdir(exist_ok=True)
    (OUT / ".nojekyll").touch()
    shutil.copytree(ROOT/"app/static", OUT/"static", dirs_exist_ok=True)
    shutil.copytree(ROOT/"db/demo/p1", OUT/"files", dirs_exist_ok=True)
    client.post("/login", data={"username":"wangqiang","password":"Demo@2026"})
    for route, name in PAGES.items():
        res = client.get(route)
        assert res.status_code == 200, route
        doc = BeautifulSoup(res.data.decode(), "html.parser")
        for node in doc.select(".profile, .subnav, form, a[href^='/persons/']"):
            if node.name == "a":
                node.unwrap()
            else:
                node.decompose()
        doc.select_one(".wordmark")["href"] = "/batches/1/compare/2"
        nav = doc.select_one("nav")
        nav.clear()
        if name == "files.html":
            doc.select_one(".page-sub").string = "课程模拟文件，可直接查看或下载归档版本。"
        for a in doc.select("a[href]"):
            url, sep, anchor = a["href"].partition("#")
            if url:
                assert url in links, (route, url)
                a["href"] = links[url] + sep + anchor
                if url.endswith("/download"):
                    a["download"] = ""
        for file, label in NAV:
            link = doc.new_tag("a", href=file)
            link.string = label
            if name == file or (file=="r2.html" and name=="r1.html"):
                link["aria-current"] = "page"
            nav.append(link)
        badge = doc.new_tag("span", attrs={"class":"profile small text-muted"})
        badge.string = "课程样例 · 只读"
        nav.insert_after(badge)
        for tag, attr in [("link","href"),("script","src")]:
            for node in doc.select(f"{tag}[{attr}]"):
                node[attr] = node[attr].lstrip("/")
        for node in doc.select("a[href],link[href],script[src]"):
            target = node.get("href", node.get("src")).split("#")[0]
            assert target in PAGES.values() or (OUT/target).is_file(), target
        assert not doc.select("form,input,textarea,select"), route
        (OUT/name).write_text(str(doc),encoding="utf8")
    print(f"Verified {len(PAGES)} pages")


if __name__ == "__main__":
    database = "pages_" + uuid.uuid4().hex
    params = {"host":"localhost","user":"postgres"}
    with psycopg.connect(dbname="postgres",autocommit=True,**params) as admin:
        ident = sql.Identifier(database)
        admin.execute(sql.SQL("CREATE DATABASE {}").format(ident))
        try:
            with tempfile.TemporaryDirectory() as directory:
                os.environ["SRDP_UPLOAD_DIR"] = directory
                with psycopg.connect(dbname=database, autocommit=True,**params) as db:
                    run_sql_files(db)
                    ensure_demo_files(db)
                    app = create_app()
                    app.config.update(TESTING=True, UPLOAD_DIR=Path(directory),
                                      DATABASE_URL=db.info.dsn, SEARCH_PATH="srdp,public")
                    build(app.test_client(),db)
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(ident))
