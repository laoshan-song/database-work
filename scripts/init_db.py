#!/usr/bin/env python
"""初始化数据库并生成演示文件。

用法：
    python scripts/init_db.py            # 建库 + 执行 db/01~06 + 生成演示文件
    python scripts/init_db.py --no-files # 只建库和执行 SQL
    python scripts/init_db.py --skip-create  # 库已存在，仅重建 schema

说明：
    * 01_schema.sql 会 DROP SCHEMA srdp CASCADE，因此本脚本适合“重置演示环境”；
    * 演示文件来自 db/demo，写入后按数据库元数据核对大小和 SHA-256。
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.pglib import ensure_libpq  # noqa: E402

ensure_libpq()

import psycopg  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
from psycopg.conninfo import conninfo_to_dict, make_conninfo  # noqa: E402

from psycopg import sql  # noqa: E402

from scripts.db_setup import ensure_demo_files, run_sql_files  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="初始化科研论文汇交平台数据库")
    parser.add_argument("--no-files", action="store_true", help="不生成演示文件")
    parser.add_argument("--skip-create", action="store_true", help="不尝试创建数据库")
    parser.add_argument("--database-url", default=None, help="覆盖 DATABASE_URL")
    return parser.parse_args()


def target_conninfo(args) -> str:
    load_dotenv(ROOT / ".env")
    return args.database_url or os.environ.get(
        "DATABASE_URL", "postgresql://postgres@localhost:5432/srdp"
    )


def ensure_database(conninfo: str) -> str:
    params = conninfo_to_dict(conninfo)
    dbname = params.get("dbname") or "srdp"
    admin_params = dict(params, dbname="postgres")
    with psycopg.connect(make_conninfo(**admin_params), autocommit=True) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (dbname,)
        ).fetchone()
        if not exists:
            conn.execute(
                sql.SQL("CREATE DATABASE {} ENCODING 'UTF8' TEMPLATE template0").format(
                    sql.Identifier(dbname)
                )
            )
            print(f"[db] 已创建数据库 {dbname}")
        else:
            print(f"[db] 数据库 {dbname} 已存在")
    return dbname


def main() -> None:
    args = parse_args()
    conninfo = target_conninfo(args)
    if not args.skip_create:
        ensure_database(conninfo)
    with psycopg.connect(conninfo, autocommit=True) as conn:
        run_sql_files(conn)
        if not args.no_files:
            ensure_demo_files(conn)
    print("\n初始化完成。启动应用：python run.py")
    print("演示账号：admin / lina / wangqiang / chenjing / zhaolei / sunhao / ops")
    print("统一密码：Demo@2026")


if __name__ == "__main__":
    main()
