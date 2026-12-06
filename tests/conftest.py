import json
import os
from datetime import date
from pathlib import Path

import pytest

from app import create_app
from app.cli import execute_script
from app.db import get_db
from app.domain import User
from app.repositories.base import all_rows, execute
from scripts.generate_seed import seed_sql
from scripts.verify_invariants import check_invariants

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 5)


@pytest.fixture(scope="session")
def database_config():
    path = Path(os.environ.get("LIBRARY_TEST_CONFIG", ROOT / ".local/test.json"))
    if path.exists():
        config = json.loads(path.read_text(encoding="utf-8"))
    elif os.environ.get("DB_NAME", "").startswith("library_test"):
        from app.config import configuration

        config = configuration()
    else:
        pytest.skip(
            "需要独立 MySQL 测试库；设置 LIBRARY_TEST_CONFIG 或 DB_NAME=library_test..."
        )
    if not config["DB_NAME"].startswith("library_test"):
        pytest.fail("安全保护：只允许清理名称以 library_test 开头的专用测试库")
    config.update(
        TESTING=True,
        SECRET_KEY="test-only-not-for-deployment",
        WTF_CSRF_ENABLED=False,
        TODAY_PROVIDER=lambda: TODAY,
    )
    return config


@pytest.fixture(scope="session")
def seed():
    return seed_sql(TODAY)


@pytest.fixture
def app(database_config, seed):
    app = create_app(database_config)
    with app.app_context():
        conn = get_db()
        existing = {
            row["TABLE_NAME"]
            for row in all_rows(
                conn,
                "SELECT TABLE_NAME FROM information_schema.tables WHERE table_schema=DATABASE()",
            )
        }
        expected = {
            "t_fine_record",
            "t_borrow_record",
            "t_book_copy",
            "t_book",
            "t_category",
            "t_user",
        }
        assert existing == expected, "测试库必须先导入六表 schema，且不得包含其他业务表"
        for table in [
            "t_fine_record",
            "t_borrow_record",
            "t_book_copy",
            "t_book",
            "t_category",
            "t_user",
        ]:
            execute(conn, "DELETE FROM " + table)
        conn.commit()
        execute_script(conn, seed)
        conn.commit()
    yield app
    with app.app_context():
        assert not any(check_invariants(get_db()).values())


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def admin():
    return User("admin", "管理员", 1, 0)


@pytest.fixture
def reader():
    return User("r001", "林同学", 0, 0)


def login(client, user="admin"):
    return client.post("/auth/login", data={"user_id": user, "password": "Library123!"})
