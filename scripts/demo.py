"""本机课堂演示。仅连接专用数据库，默认保留上一次进度。"""
import argparse
import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
URL = "postgresql://postgres@localhost:5432/srdp_classroom_1214"
os.environ["DATABASE_URL"] = URL
os.environ["SRDP_UPLOAD_DIR"] = str(ROOT / "instance" / "classroom")
os.environ["SRDP_SEARCH_PATH"] = "srdp,public"

from app import create_app
from scripts.init_db import ensure_database
from scripts.db_setup import ensure_demo_files, run_sql_files
import psycopg


def prepare(reset=False):
    ensure_database(URL)
    with psycopg.connect(URL, autocommit=True, options="-c search_path=srdp,public") as conn:
        with conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(20261214)")
            if reset or not conn.execute("SELECT to_regclass('srdp.submission_batch')").fetchone()[0]:
                run_sql_files(conn)
        ensure_demo_files(conn)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="清空课堂演示库并恢复初始论文与归档记录")
    parser.add_argument("--port", type=int, default=5068)
    args = parser.parse_args()
    prepare(args.reset)
    app = create_app()
    app.config.update(CLASSROOM=True, SECRET_KEY=secrets.token_hex(32), SESSION_COOKIE_NAME="srdp_classroom")
    app.config["TEMPLATES_AUTO_RELOAD"] = True
    app.run(host="127.0.0.1", port=args.port, debug=False, use_reloader=False)
