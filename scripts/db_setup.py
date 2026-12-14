"""本地重置和部署初始化共享的 SQL 与演示文件。"""
import hashlib
import os
from pathlib import Path

from app.pglib import ensure_libpq

ensure_libpq()

import psycopg  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

SQL_FILES = [
    "01_schema.sql",
    "02_views.sql",
    "03_functions.sql",
    "04_triggers.sql",
    "05_indexes.sql",
    "06_seed.sql",
]

DEMO_PREFIX = b"SRDP-DEMO:"


def run_sql_files(conn: psycopg.Connection) -> None:
    with conn.transaction():
        conn.execute("CREATE TEMP TABLE demo_payload(key text PRIMARY KEY, content bytea) ON COMMIT DROP")
        for sample in (ROOT / "db" / "demo").glob("*/*"):
            conn.execute("INSERT INTO demo_payload VALUES (%s,%s)",
                         (sample.relative_to(ROOT / "db").as_posix(), sample.read_bytes()))
        for name in SQL_FILES:
            path = ROOT / "db" / name
            print(f"[sql] 执行 {name} ...", flush=True)
            conn.execute(path.read_text(encoding="utf-8"))


def ensure_demo_files(conn: psycopg.Connection) -> None:
    upload_dir = Path(os.environ.get("SRDP_UPLOAD_DIR") or (ROOT / "uploads"))
    upload_dir.mkdir(parents=True, exist_ok=True)

    rows = conn.execute(
        """
        SELECT storage_key, size_bytes, sha256
          FROM srdp.file_object
         WHERE storage_key LIKE 'demo/%'
         ORDER BY file_id
        """
    ).fetchall()

    written = skipped = 0
    for storage_key, size_bytes, sha256 in rows:
        path = upload_dir / storage_key
        sample = ROOT / "db" / storage_key
        content = DEMO_PREFIX + storage_key.encode("utf-8")
        if sample.is_file() and hashlib.sha256(content).hexdigest() != sha256:
            content = sample.read_bytes()
        actual = hashlib.sha256(content).hexdigest()
        if len(content) != size_bytes or actual != sha256:
            raise SystemExit(
                f"演示文件校验失败：{storage_key} "
                f"(size {len(content)}/{size_bytes}, sha256 {actual[:12]}/{sha256[:12]})"
            )
        if path.is_file() and path.read_bytes() == content:
            skipped += 1
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        written += 1

    print(f"[bootstrap] 演示文件：新生成 {written}，已存在 {skipped}，目录 {upload_dir}")
