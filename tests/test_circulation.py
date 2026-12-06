from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.db import get_db
from app.domain import BusinessError
from app.repositories import borrow_repository as repo
from app.repositories.base import execute, one
from app.services import circulation_service as service
from app.services.catalog_service import save_catalog, update_reader
from app.services.query_service import list_data

from .conftest import TODAY


def test_borrow_limit_and_state(app, admin):
    with app.app_context():
        for barcode in ["LIB0001", "LIB0007", "LIB0008"]:
            result = service.borrow_book(admin, "r001", barcode)
            assert result["due_date"] == TODAY + timedelta(days=30)
        assert (
            one(
                get_db(),
                "SELECT COUNT(*) AS n FROM t_borrow_record WHERE user_id='r001' AND status=0",
            )["n"]
            == 5
        )
        with pytest.raises(BusinessError, match="已借满"):
            service.borrow_book(admin, "r001", "LIB0009")
        assert (
            one(get_db(), "SELECT status FROM t_book_copy WHERE copy_id='C009'")[
                "status"
            ]
            == 0
        )


@pytest.mark.parametrize(
    "user,barcode,code",
    [
        ("r004", "LIB0001", "READER_UNAVAILABLE"),
        ("admin", "LIB0001", "READER_UNAVAILABLE"),
        ("r001", "LIB0002", "COPY_UNAVAILABLE"),
        ("r001", "LIB0006", "COPY_UNAVAILABLE"),
        ("missing", "LIB0001", "NOT_FOUND"),
    ],
)
def test_borrow_rejects(app, admin, user, barcode, code):
    with app.app_context(), pytest.raises(BusinessError) as exc:
        service.borrow_book(admin, user, barcode)
    assert exc.value.code == code


def test_return_overdue_and_repeat(app, admin):
    with app.app_context():
        result = service.return_book(admin, "LIB0003")
        assert result["amount"] == Decimal("0.30") and result["overdue_days"] == 3
        assert (
            one(get_db(), "SELECT * FROM t_fine_record WHERE record_id=2")["is_paid"]
            == 0
        )
        with pytest.raises(BusinessError):
            service.return_book(admin, "LIB0003")
        assert (
            one(get_db(), "SELECT COUNT(*) AS n FROM t_fine_record WHERE record_id=2")[
                "n"
            ]
            == 1
        )


def test_due_today_and_suspended_return(app, admin):
    with app.app_context():
        execute(
            get_db(),
            "UPDATE t_borrow_record SET due_date=%s WHERE record_id=1",
            (TODAY,),
        )
        get_db().commit()
        update_reader(admin, "r001", {"name": "林同学", "status": 1})
        result = service.return_book(admin, "LIB0002")
        assert result["amount"] == 0 and result["fine_id"] is None


def test_renew_once_due_today_suspended(app, admin, reader):
    with app.app_context():
        execute(
            get_db(),
            "UPDATE t_borrow_record SET due_date=%s WHERE record_id=1",
            (TODAY,),
        )
        get_db().commit()
        update_reader(admin, "r001", {"name": "林同学", "status": 1})
        assert service.renew_borrow(reader, 1)["due_date"] == TODAY + timedelta(days=30)
        with pytest.raises(BusinessError) as exc:
            service.renew_borrow(reader, 1)
        assert exc.value.code == "RENEW_LIMIT"


@pytest.mark.parametrize(
    "record,code", [(2, "NOT_FOUND"), (3, "RENEW_LIMIT"), (4, "NOT_FOUND")]
)
def test_renew_rejects(app, reader, record, code):
    with app.app_context(), pytest.raises(BusinessError) as exc:
        service.renew_borrow(reader, record)
    assert exc.value.code == code


def test_admin_overdue_and_returned_cannot_renew(app, admin):
    with app.app_context():
        for record, code in [(2, "RECORD_OVERDUE"), (4, "ALREADY_RETURNED")]:
            with pytest.raises(BusinessError) as exc:
                service.renew_borrow(admin, record)
            assert exc.value.code == code


def test_overdue_no_write_and_fine_payment(app, admin):
    with app.app_context():
        count = one(get_db(), "SELECT COUNT(*) AS n FROM t_fine_record")["n"]
        data = list_data("overdue", admin, {})
        assert data["total"] == 1 and data["rows"][0]["amount"] == Decimal("0.30")
        assert one(get_db(), "SELECT COUNT(*) AS n FROM t_fine_record")["n"] == count
        fine = one(get_db(), "SELECT fine_id FROM t_fine_record WHERE record_id=4")[
            "fine_id"
        ]
        for _ in range(2):
            assert service.mark_fine_paid(admin, fine)["is_paid"] == 1


def test_borrow_rollback_after_insert(app, admin, monkeypatch):
    def fail(*args):
        raise RuntimeError("injected after record insert")

    monkeypatch.setattr(repo, "change_copy_state", fail)
    with app.app_context():
        with pytest.raises(RuntimeError):
            service.borrow_book(admin, "r001", "LIB0001")
        assert (
            one(
                get_db(),
                "SELECT COUNT(*) AS n FROM t_borrow_record WHERE copy_id='C001'",
            )["n"]
            == 0
        )
        assert (
            one(get_db(), "SELECT status FROM t_book_copy WHERE copy_id='C001'")[
                "status"
            ]
            == 0
        )


def test_return_rollback_before_fine(app, admin, monkeypatch):
    def fail(*args):
        raise RuntimeError("injected before fine insert")

    monkeypatch.setattr(service, "insert", fail)
    with app.app_context():
        with pytest.raises(RuntimeError):
            service.return_book(admin, "LIB0003")
        assert (
            one(get_db(), "SELECT status FROM t_borrow_record WHERE record_id=2")[
                "status"
            ]
            == 0
        )
        assert (
            one(get_db(), "SELECT status FROM t_book_copy WHERE copy_id='C003'")[
                "status"
            ]
            == 1
        )
        assert (
            one(get_db(), "SELECT COUNT(*) AS n FROM t_fine_record WHERE record_id=2")[
                "n"
            ]
            == 0
        )


def test_fine_overflow_rolls_back(app, admin):
    with app.app_context():
        execute(
            get_db(),
            "UPDATE t_borrow_record SET borrow_date='1990-01-01',due_date='1990-02-01' WHERE record_id=2",
        )
        get_db().commit()
        with pytest.raises(BusinessError) as exc:
            service.return_book(admin, "LIB0003")
        assert exc.value.code == "FINE_RANGE"
        assert (
            one(get_db(), "SELECT return_date FROM t_borrow_record WHERE record_id=2")[
                "return_date"
            ]
            is None
        )


@pytest.mark.parametrize(
    "days,amount",
    [(-1, "0.00"), (0, "0.00"), (3, "0.30"), (9999, "999.90"), (10000, "1000.00")],
)
def test_decimal_exact(days, amount):
    assert service.fine_amount(days) == Decimal(amount)


def test_calendar_year_boundary(app, admin):
    app.config["TODAY_PROVIDER"] = lambda: date(2026, 12, 31)
    with app.app_context():
        assert service.borrow_book(admin, "r003", "LIB0001")["due_date"] == date(
            2027, 1, 30
        )


def test_copy_cannot_bypass_borrow(app, admin):
    with app.app_context():
        for copy_id, status in [("C002", 0), ("C001", 1)]:
            with pytest.raises(BusinessError):
                save_catalog(
                    admin, "copies", {"location": "新位置", "status": status}, copy_id
                )
