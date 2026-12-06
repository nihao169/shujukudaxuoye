import click
import pymysql
import pytest

from app.cli import initialize_empty_database
from app.db import get_db, transaction
from app.repositories.base import execute, one


@pytest.mark.parametrize(
    "sql,expected_code",
    [
        ("UPDATE t_user SET role=7 WHERE user_id='r001'", 3819),
        ("UPDATE t_borrow_record SET renew_count=2 WHERE record_id=1", 3819),
        ("UPDATE t_borrow_record SET status=1 WHERE record_id=1", 3819),
        ("UPDATE t_book_copy SET status=8 WHERE copy_id='C001'", 3819),
        ("DELETE FROM t_category WHERE category_id=1", (1217, 1451)),
        (
            "INSERT INTO t_book_copy (copy_id,barcode,book_id,location) VALUES ('FAIL','LIB0001','B001','一楼')",
            1062,
        ),
        (
            "INSERT INTO t_fine_record (record_id,overdue_days,amount) VALUES (4,3,0.30)",
            1062,
        ),
    ],
)
def test_database_constraints(app, sql, expected_code):
    with (
        app.app_context(),
        pytest.raises(pymysql.MySQLError) as error,
        transaction() as conn,
    ):
        execute(conn, sql)
    expected_codes = (
        expected_code if isinstance(expected_code, tuple) else (expected_code,)
    )
    assert error.value.args[0] in expected_codes


def test_init_refuses_nonempty(app):
    with app.app_context():
        before = one(get_db(), "SELECT COUNT(*) AS n FROM t_book")["n"]
        with pytest.raises(click.ClickException):
            initialize_empty_database(get_db(), "", "")
        assert one(get_db(), "SELECT COUNT(*) AS n FROM t_book")["n"] == before
