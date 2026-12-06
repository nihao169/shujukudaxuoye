from app import clock
from app.config import PAGE_SIZE
from app.db import get_db
from app.domain import ensure, require_found
from app.repositories import catalog_repository as catalog
from app.repositories.base import all_rows, one

from .circulation_service import fine_amount


def page_number(value):
    ensure(
        str(value).isascii() and str(value).isdigit() and 1 <= int(value) <= 1000000,
        "BAD_PAGE",
        "页码应为 1 至 1000000 的整数。",
        400,
    )
    return int(value)


def paginate(rows, total, page):
    return {
        "rows": rows,
        "total": total,
        "page": page,
        "pages": max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE),
    }


def search_books(filters, page=1):
    page = page_number(page)
    title, author = filters.get("title", "").strip(), filters.get("author", "").strip()
    ensure(len(title) <= 100 and len(author) <= 50, "BAD_SEARCH", "检索条件过长。", 400)
    rows, total = catalog.search_books(
        get_db(), title, author, (page - 1) * PAGE_SIZE, PAGE_SIZE
    )
    return paginate(rows, total, page)


def book_detail(book_id):
    row = require_found(catalog.book_detail(get_db(), book_id))
    row["copies"] = catalog.copies(get_db(), book_id)
    return row


def list_data(kind, actor, filters, page=1):
    page = page_number(page)
    today = clock.today()
    where, params = [], []
    user_id = filters.get("user_id", "").strip() if actor.is_admin else actor.user_id
    ensure(len(user_id) <= 20, "BAD_FILTER", "用户 ID 过长。", 400)
    if user_id:
        where.append("r.user_id=%s")
        params.append(user_id)
    select = "r.*,u.name,b.title,c.barcode,c.location"
    joins = """ FROM t_borrow_record r JOIN t_user u ON u.user_id=r.user_id
        JOIN t_book_copy c ON c.copy_id=r.copy_id JOIN t_book b ON b.book_id=c.book_id"""
    if kind == "fines":
        select += ",f.fine_id,f.amount,f.overdue_days,f.is_paid"
        joins += " JOIN t_fine_record f ON f.record_id=r.record_id"
        state = filters.get("is_paid", "")
        ensure(state in ("", "0", "1"), "BAD_FILTER", "缴费状态无效。", 400)
        if state:
            where.append("f.is_paid=%s")
            params.append(int(state))
    elif kind == "overdue":
        where.extend(["r.status=0", "r.return_date IS NULL", "r.due_date<%s"])
        params.append(today)
    else:
        state = filters.get("status", "")
        ensure(state in ("", "0", "1"), "BAD_FILTER", "借阅状态无效。", 400)
        if state:
            where.append("r.status=%s")
            params.append(int(state))
    clause = " WHERE " + " AND ".join(where) if where else ""
    total = one(get_db(), "SELECT COUNT(*) AS n" + joins + clause, params)["n"]
    rows = all_rows(
        get_db(),
        "SELECT "
        + select
        + joins
        + clause
        + " ORDER BY r.record_id DESC LIMIT %s OFFSET %s",
        [*params, PAGE_SIZE, (page - 1) * PAGE_SIZE],
    )
    for row in rows:
        row["can_renew"] = (
            row["status"] == 0 and row["renew_count"] == 0 and today <= row["due_date"]
        )
        if kind == "overdue":
            row["overdue_days"] = (today - row["due_date"]).days
            row["amount"] = fine_amount(row["overdue_days"])
    return paginate(rows, total, page)
