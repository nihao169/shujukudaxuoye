from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from app.db import get_db
from app.domain import BusinessError
from app.repositories.base import one
from app.services import circulation_service as service
from scripts.verify_invariants import check_invariants


def race(app, calls):
    barrier = Barrier(len(calls))

    def worker(call):
        with app.app_context():
            connection_id = one(get_db(), "SELECT CONNECTION_ID() AS n")["n"]
            barrier.wait(timeout=10)
            try:
                return connection_id, "ok", call()
            except BusinessError as error:
                return connection_id, error.code, None

    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        futures = [pool.submit(worker, call) for call in calls]
        results = [future.result(timeout=25) for future in futures]
    assert len({result[0] for result in results}) == len(calls)
    with app.app_context():
        assert not any(check_invariants(get_db()).values())
    return results


def test_same_copy_only_once(app, admin):
    results = race(
        app,
        [
            lambda: service.borrow_book(admin, "r001", "LIB0001"),
            lambda: service.borrow_book(admin, "r003", "LIB0001"),
        ],
    )
    assert sum(row[1] == "ok" for row in results) == 1
    with app.app_context():
        assert (
            one(
                get_db(),
                "SELECT COUNT(*) AS n FROM t_borrow_record WHERE copy_id='C001' AND status=0",
            )["n"]
            == 1
        )


def test_same_reader_cannot_exceed_five(app, admin):
    with app.app_context():
        service.borrow_book(admin, "r001", "LIB0001")
        service.borrow_book(admin, "r001", "LIB0007")
    results = race(
        app,
        [
            lambda: service.borrow_book(admin, "r001", "LIB0008"),
            lambda: service.borrow_book(admin, "r001", "LIB0009"),
        ],
    )
    assert sorted(row[1] for row in results) == ["BORROW_LIMIT", "ok"]
    with app.app_context():
        assert (
            one(
                get_db(),
                "SELECT COUNT(*) AS n FROM t_borrow_record WHERE user_id='r001' AND status=0",
            )["n"]
            == 5
        )


def test_renew_and_return_serialize(app, admin, reader):
    with app.app_context():
        old_due = one(
            get_db(), "SELECT due_date FROM t_borrow_record WHERE record_id=1"
        )["due_date"]
    results = race(
        app,
        [
            lambda: service.renew_borrow(reader, 1),
            lambda: service.return_book(admin, "LIB0002"),
        ],
    )
    assert results[1][1] == "ok"
    assert results[0][1] in ("ok", "ALREADY_RETURNED")
    with app.app_context():
        record = one(get_db(), "SELECT * FROM t_borrow_record WHERE record_id=1")
        assert record["status"] == 1
        assert record["due_date"] == old_due + timedelta(
            days=30 if results[0][1] == "ok" else 0
        )
