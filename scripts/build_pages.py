"""Publish the course sign-in page, illustrated manual and read-only sample archive."""
import os
import shutil
import sys
import tempfile
import uuid
from pathlib import Path

from bs4 import BeautifulSoup
from flask import render_template

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import create_app
from scripts.case_data import sample
from scripts.db_setup import run_sql_files, ensure_demo_files
import psycopg
from psycopg import sql

OUT = ROOT / "public"
COURSE_SITE = "https://159.138.159.18.sslip.io"
PAGES = {
    "/home": "archive.html",
    "/access": "grants.html",
    "/guide": "guide.html",
    "/batches/1/compare/2": "revisions.html",
    "/papers/1": "paper.html",
    "/batches/1": "round-1.html",
    "/batches/2": "round-2.html",
    "/trace/1": "r1.html",
    "/trace/2": "r2.html",
    "/access/browse": "files.html",
}
NAV = [("paper.html","论文"), ("revisions.html","两次提交"), ("r2.html","查图表来源"),
       ("files.html","找文件"), ("grants.html","下载申请")]


def build(client, db):
    links = dict(PAGES)
    links["/login"] = "index.html"
    links["/demo"] = "demo.html"
    platform = client.application.config["PLATFORM_URL"]
    expiry = "2027-01-14T00:00:00+08:00" if platform == COURSE_SITE else None
    links["/batches/2/compare/1"] = "revisions.html"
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
    with client.application.test_request_context("/demo"):
        example = render_template("demo.html", static_site=True, **sample(db))
        (OUT / "demo.html").write_text(example,encoding="utf8")
    client.post("/login", data={"username":"wangqiang","password":"Demo@2026"})
    for route, name in PAGES.items():
        if name == "grants.html":
            client.post("/logout")
            client.post("/login", data={"username":"sunhao","password":"Demo@2026"})
        res = client.get(route)
        if name == "grants.html":
            client.post("/logout")
            client.post("/login", data={"username":"wangqiang","password":"Demo@2026"})
        assert res.status_code == 200, route
        doc = BeautifulSoup(res.data.decode(), "html.parser")
        for node in doc.select(".profile, body:not(.portal) .subnav, form, a[href^='/persons/']"):
            if node.name == "a":
                node.unwrap()
            else:
                node.decompose()
        doc.select_one(".wordmark")["href"] = "/home"
        nav = doc.select_one("nav")
        nav.clear()
        if name == "grants.html":
            doc.select_one(".page-sub").string = "孙浩 · 数据使用者"
            for link in doc.select("a[download], a[href$='/download']"):
                link.decompose()
        for a in doc.select("a[href]"):
            url, sep, anchor = a["href"].partition("#")
            if url == "index.html" or url.startswith("static/manual/"):
                continue
            if url and not url.startswith("https://"):
                assert url in links, (route, url)
                a["href"] = links[url] + sep + anchor
                if url.endswith("/download"):
                    a["download"] = ""
        guide_nav = [("index.html","登录平台"),("guide.html","演示手册"),("demo.html","课堂演示")]
        for file, label in (guide_nav if name == "guide.html" else NAV):
            link = doc.new_tag("a", href=file)
            link.string = label
            if name == file or (file=="r2.html" and name=="r1.html"):
                link["aria-current"] = "page"
            nav.append(link)
        for a in doc.find_all("a",href=platform + "/login"):
            a["href"] = "index.html"
        doc.select_one(".wordmark")["href"] = "index.html" if name in ("archive.html", "guide.html") else "paper.html"
        for img in doc.select("img[src]"):
            img["src"] = img["src"].lstrip("/")
            assert (OUT / img["src"]).is_file()
        for tag, attr in [("link","href"),("script","src")]:
            for node in doc.select(f"{tag}[{attr}]"):
                node[attr] = node[attr].lstrip("/")
        for node in doc.select("a[href],link[href],script[src]"):
            target = node.get("href", node.get("src")).split("#")[0]
            if not target:
                assert doc.find(id=node["href"][1:]), node["href"]
                continue
            assert target.startswith("https://") or target == "index.html" or target in PAGES.values() or (OUT/target).is_file(), target
        assert not doc.select("form,input,textarea,select"), route
        (OUT/name).write_text(str(doc),encoding="utf8")
    lesson = BeautifulSoup(example, "html.parser")
    assert len(lesson.select("section[data-target]")) == 6
    for step in lesson.select("section[data-target]"):
        assert (OUT / step["data-target"]).is_file(), step
    for a in lesson.select("a[href]"):
        target, _, anchor = a["href"].partition("#")
        if target and target != "index.html":
            assert (OUT / target).is_file(), target
        if anchor:
            html = (OUT / target).read_text(encoding="utf8") if target else example
            assert BeautifulSoup(html,"html.parser").find(id=anchor), a["href"]
    with client.application.test_request_context("/login"):
        page = render_template("login.html",static_site=True,platform_url=platform,expiry=expiry)
    form = BeautifulSoup(page,"html.parser").select_one("form")
    assert form["method"] == "post" and form["action"] == (platform + "/login" if platform else "")
    for filename in ("index.html", "login.html"):
        (OUT / filename).write_text(page,encoding="utf8")
    print(f"Verified {len(PAGES)+3} pages")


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
                    platform = os.environ.get("PLATFORM_URL", "").rstrip("/")
                    if platform and not platform.startswith("https://"):
                        raise ValueError("PLATFORM_URL must use HTTPS")
                    app.config.update(PAGES_EXPORT=True, PLATFORM_URL=platform)
                    build(app.test_client(),db)
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(ident))
