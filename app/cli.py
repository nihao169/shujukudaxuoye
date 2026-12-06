from pathlib import Path

import click

from .db import get_db
from .repositories.base import one

ROOT = Path(__file__).resolve().parents[1]


def execute_script(conn, content):
    # 仅执行本项目无存储程序、无字符串内分号的 DDL/种子脚本。
    for statement in content.split(";"):
        if statement.strip():
            with conn.cursor() as cursor:
                cursor.execute(statement)


def initialize_empty_database(conn, schema, seed):
    count = one(
        conn,
        """SELECT COUNT(*) AS n FROM information_schema.tables
        WHERE table_schema=DATABASE()""",
    )["n"]
    if count:
        raise click.ClickException("目标库不是空库，已停止；不会覆盖或删除任何已有表。")
    # MySQL DDL 隐式提交；失败时保留已建表供诊断，不自动清库。
    execute_script(conn, schema)
    try:
        execute_script(conn, seed)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def register_commands(app):
    @app.cli.command("init-db")
    def init_db():
        """在现有空库中建六张表并导入演示数据。"""
        initialize_empty_database(
            get_db(),
            (ROOT / "sql/01_schema.sql").read_text(encoding="utf-8"),
            (ROOT / "sql/02_seed.sql").read_text(encoding="utf-8"),
        )
        click.echo("六张表与演示数据已初始化。演示账号密码见 README。")

    @app.cli.command("check-db")
    def check_db():
        """只读检查借阅、副本和罚金一致性。"""
        from scripts.verify_invariants import check_invariants

        issues = check_invariants(get_db())
        if any(issues.values()):
            raise click.ClickException(str(issues))
        click.echo("全部一致性检查通过。")
