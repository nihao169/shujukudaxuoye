from datetime import timedelta
from decimal import Decimal

from flask import current_app

from app import clock
from app.config import BORROW_DAYS, BORROW_LIMIT, DAILY_FINE, MAX_FINE, RENEW_LIMIT
from app.db import get_db, transaction
from app.domain import BusinessError, ensure, require_admin, require_found
from app.repositories import borrow_repository as repo
from app.repositories.base import execute, insert, one
from app.repositories.user_repository import lock_user


def fine_amount(days):
    return (Decimal(max(0, days)) * DAILY_FINE).quantize(Decimal("0.01"))


def consistent(condition):
    ensure(
        condition, "INCONSISTENT_STATE", "馆藏状态与借阅记录不一致，请联系管理员检查。"
    )


def borrow_book(actor, user_id, barcode):
    require_admin(actor)
    today = clock.today()
    due = today + timedelta(days=BORROW_DAYS)
    with transaction() as conn:
        user = require_found(lock_user(conn, user_id))
        ensure(
            user["role"] == 0 and user["status"] == 0,
            "READER_UNAVAILABLE",
            "只有正常状态的读者可以借书。",
        )
        count = one(
            conn,
            """SELECT COUNT(*) AS n FROM t_borrow_record
            WHERE user_id=%s AND status=0 AND return_date IS NULL""",
            (user_id,),
        )["n"]
        ensure(count < BORROW_LIMIT, "BORROW_LIMIT", "该读者已借满 5 本图书。")
        copy = require_found(repo.lock_copy_by_barcode(conn, barcode))
        ensure(copy["status"] == 0, "COPY_UNAVAILABLE", "该副本当前不在架，无法借阅。")
        consistent(repo.active_record(conn, copy["copy_id"], locking=True) is None)
        record_id = repo.create_record(conn, user_id, copy["copy_id"], today, due)
        consistent(repo.change_copy_state(conn, copy["copy_id"], 0, 1) == 1)
        title = one(
            conn, "SELECT title FROM t_book WHERE book_id=%s", (copy["book_id"],)
        )["title"]
    current_app.logger.info(
        "borrow actor=%s record=%s user=%s", actor.user_id, record_id, user_id
    )
    return {
        "record_id": record_id,
        "borrow_date": today,
        "due_date": due,
        "title": title,
        "reader": user["name"],
    }


def _lock_original(conn, original):
    user = require_found(lock_user(conn, original["user_id"]))
    copy = require_found(repo.lock_copy(conn, original["copy_id"]))
    record = require_found(repo.lock_record(conn, original["record_id"]))
    consistent(
        record["user_id"] == original["user_id"]
        and record["copy_id"] == original["copy_id"]
    )
    ensure(
        record["status"] == 0 and record["return_date"] is None,
        "ALREADY_RETURNED",
        "该借阅记录已经归还，不能重复操作。",
    )
    consistent(copy["status"] == 1)
    return record, copy, user


def return_book(actor, barcode):
    require_admin(actor)
    today = clock.today()
    conn = get_db()
    copy = require_found(
        one(conn, "SELECT * FROM t_book_copy WHERE barcode=%s", (barcode,))
    )
    original = repo.active_record(conn, copy["copy_id"])
    ensure(
        original is not None, "ALREADY_RETURNED", "该副本没有未归还记录，请勿重复归还。"
    )
    with transaction() as conn:
        record, copy, user = _lock_original(conn, original)
        consistent(today >= record["borrow_date"])
        days = max(0, (today - record["due_date"]).days)
        amount = fine_amount(days)
        ensure(
            amount <= MAX_FINE,
            "FINE_RANGE",
            "罚金超过 999.99 元字段上限，需先调整数据库设计。",
        )
        changed = execute(
            conn,
            """UPDATE t_borrow_record SET return_date=%s,status=1
            WHERE record_id=%s AND status=0 AND return_date IS NULL""",
            (today, record["record_id"]),
        )
        consistent(changed == 1)
        consistent(repo.change_copy_state(conn, copy["copy_id"], 1, 0) == 1)
        fine_id = None
        if days:
            fine_id = insert(
                conn,
                """INSERT INTO t_fine_record
                (record_id,overdue_days,amount) VALUES (%s,%s,%s)""",
                (record["record_id"], days, amount),
            )
        title = one(
            conn, "SELECT title FROM t_book WHERE book_id=%s", (copy["book_id"],)
        )["title"]
    current_app.logger.info(
        "return actor=%s record=%s user=%s",
        actor.user_id,
        record["record_id"],
        record["user_id"],
    )
    return {
        "record_id": record["record_id"],
        "return_date": today,
        "overdue_days": days,
        "amount": amount,
        "fine_id": fine_id,
        "title": title,
        "reader": user["name"],
    }


def renew_borrow(actor, record_id):
    today = clock.today()
    original = require_found(
        one(get_db(), "SELECT * FROM t_borrow_record WHERE record_id=%s", (record_id,))
    )
    if not actor.is_admin and original["user_id"] != actor.user_id:
        raise BusinessError("NOT_FOUND", "没有找到对应记录。", 404)
    with transaction() as conn:
        record, _, _ = _lock_original(conn, original)
        if not actor.is_admin and record["user_id"] != actor.user_id:
            raise BusinessError("NOT_FOUND", "没有找到对应记录。", 404)
        ensure(today <= record["due_date"], "RECORD_OVERDUE", "借阅已逾期，无法续借。")
        ensure(
            record["renew_count"] < RENEW_LIMIT, "RENEW_LIMIT", "每笔借阅最多续借一次。"
        )
        due = record["due_date"] + timedelta(days=BORROW_DAYS)
        changed = execute(
            conn,
            """UPDATE t_borrow_record SET due_date=%s,renew_count=renew_count+1
            WHERE record_id=%s AND status=0 AND renew_count=0""",
            (due, record_id),
        )
        consistent(changed == 1)
    current_app.logger.info("renew actor=%s record=%s", actor.user_id, record_id)
    return {"record_id": record_id, "due_date": due, "renew_count": 1}


def mark_fine_paid(actor, fine_id):
    require_admin(actor)
    with transaction() as conn:
        require_found(
            one(
                conn,
                "SELECT fine_id FROM t_fine_record WHERE fine_id=%s FOR UPDATE",
                (fine_id,),
            )
        )
        execute(
            conn,
            "UPDATE t_fine_record SET is_paid=1 WHERE fine_id=%s AND is_paid=0",
            (fine_id,),
        )
    current_app.logger.info("fine_paid actor=%s fine=%s", actor.user_id, fine_id)
    return {"fine_id": fine_id, "is_paid": 1}
