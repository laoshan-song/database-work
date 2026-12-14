#!/usr/bin/env python
"""云端启动引导：空库自动建表与导入演示数据，已有 schema 时只补齐演示文件。

用于 Render / Railway 等平台，在每次进程启动时执行：
    python scripts/bootstrap_db.py

设计要点：
    * 绝不删除已有 schema，避免重启或重新部署清空业务数据；
    * 使用 PostgreSQL advisory lock，多个 worker 同时启动时只初始化一次；
    * 演示文件放在临时磁盘时，重启后会根据 file_object 记录重新生成。
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.pglib import ensure_libpq  # noqa: E402

ensure_libpq()

import psycopg  # noqa: E402

from scripts.db_setup import ensure_demo_files, run_sql_files  # noqa: E402

LOCK_KEY = 728374


def database_url() -> str:
    return os.environ.get(
        "DATABASE_URL", "postgresql://postgres@localhost:5432/srdp"
    )


def schema_ready(conn: psycopg.Connection) -> bool:
    row = conn.execute(
        "SELECT to_regclass('srdp.submission_batch') IS NOT NULL AS ok"
    ).fetchone()
    return bool(row and row[0])


def connect_with_retry(url: str, attempts: int = 20, delay: float = 2.0) -> psycopg.Connection:
    last_error: Exception | None = None
    for index in range(1, attempts + 1):
        try:
            return psycopg.connect(url, autocommit=True)
        except psycopg.OperationalError as exc:
            last_error = exc
            print(
                f"[bootstrap] 数据库暂未就绪，{delay:.0f}s 后重试 ({index}/{attempts})",
                flush=True,
            )
            time.sleep(delay)
    raise SystemExit(f"数据库连接失败：{last_error}")


def main() -> None:
    url = database_url()
    with connect_with_retry(url) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (LOCK_KEY,))
        try:
            if schema_ready(conn):
                print("[bootstrap] 数据库已初始化，跳过建表")
            else:
                print("[bootstrap] 检测到空数据库，开始初始化")
                run_sql_files(conn)
            ensure_demo_files(conn)
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))
    print("[bootstrap] 完成")


if __name__ == "__main__":
    main()
