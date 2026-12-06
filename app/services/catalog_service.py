from werkzeug.security import generate_password_hash

from app.config import PAGE_SIZE
from app.db import get_db, transaction
from app.domain import ensure, require_admin, require_found
from app.repositories.base import all_rows, execute, insert, one
from app.repositories.borrow_repository import active_record, lock_copy
from app.repositories.user_repository import lock_user

from .query_service import page_number, paginate

# SQL 标识符只来自此固定映射，不能由请求传入。
TABLES = {
    "categories": ("t_category", "category_id", ["category_name"]),
    "books": ("t_book", "book_id", ["title", "author", "category_id", "description"]),
    "copies": ("t_book_copy", "copy_id", ["location", "status"]),
}


def list_readers(actor, page=1):
    require_admin(actor)
    page = page_number(page)
    total = one(get_db(), "SELECT COUNT(*) AS n FROM t_user WHERE role=0")["n"]
    rows = all_rows(
        get_db(),
        """SELECT user_id,name,status FROM t_user WHERE role=0
        ORDER BY user_id LIMIT %s OFFSET %s""",
        (PAGE_SIZE, (page - 1) * PAGE_SIZE),
    )
    return paginate(rows, total, page)


def create_reader(actor, data):
    require_admin(actor)
    with transaction() as conn:
        execute(
            conn,
            "INSERT INTO t_user (user_id,password,name) VALUES (%s,%s,%s)",
            (data["user_id"], generate_password_hash(data["password"]), data["name"]),
        )


def update_reader(actor, user_id, data):
    require_admin(actor)
    with transaction() as conn:
        user = require_found(lock_user(conn, user_id))
        ensure(user["role"] == 0, "FORBIDDEN", "不能通过读者管理修改管理员。", 403)
        execute(
            conn,
            "UPDATE t_user SET name=%s,status=%s WHERE user_id=%s",
            (data["name"], int(data["status"]), user_id),
        )


def save_catalog(actor, kind, data, item_id=None):
    require_admin(actor)
    table, key, fields = TABLES[kind]
    values = {field: data[field] for field in fields}
    if kind == "books":
        values["category_id"] = (
            int(values["category_id"]) if values["category_id"] else None
        )
    if kind == "copies":
        values["status"] = int(values["status"])
    with transaction() as conn:
        if item_id is not None:
            if kind == "copies":
                copy = require_found(lock_copy(conn, item_id))
                active = active_record(conn, item_id, locking=True)
                ensure(
                    (copy["status"] == 1) == (active is not None),
                    "INCONSISTENT_STATE",
                    "副本与借阅记录不一致，请先检查。",
                )
                if active:
                    ensure(
                        values["status"] == 1,
                        "COPY_BORROWED",
                        "借出中的副本只能保持借出状态。",
                    )
                else:
                    ensure(
                        values["status"] in (0, 2),
                        "BAD_COPY_STATE",
                        "没有活动借阅的副本不能设为借出。",
                    )
            else:
                require_found(
                    one(
                        conn,
                        f"SELECT {key} FROM {table} WHERE {key}=%s FOR UPDATE",
                        (item_id,),
                    )
                )
            assignment = ",".join(field + "=%s" for field in fields)
            execute(
                conn,
                f"UPDATE {table} SET {assignment} WHERE {key}=%s",
                [*values.values(), item_id],
            )
        else:
            if kind == "copies":
                ensure(
                    values["status"] in (0, 2),
                    "BAD_COPY_STATE",
                    "初始副本只能为在架或遗失。",
                )
                values = {
                    key: data[key],
                    "barcode": data["barcode"],
                    "book_id": data["book_id"],
                    **values,
                }
            elif kind == "books":
                values = {key: data[key], **values}
            names = ",".join(values)
            placeholders = ",".join(["%s"] * len(values))
            return insert(
                conn,
                f"INSERT INTO {table} ({names}) VALUES ({placeholders})",
                list(values.values()),
            )


def delete_catalog(actor, kind, item_id):
    require_admin(actor)
    table, key, _ = TABLES[kind]
    references = {
        "categories": ("t_book", "category_id"),
        "books": ("t_book_copy", "book_id"),
        "copies": ("t_borrow_record", "copy_id"),
    }
    ref_table, ref_key = references[kind]
    with transaction() as conn:
        require_found(
            one(
                conn, f"SELECT {key} FROM {table} WHERE {key}=%s FOR UPDATE", (item_id,)
            )
        )
        linked = one(
            conn,
            f"SELECT {ref_key} FROM {ref_table} WHERE {ref_key}=%s LIMIT 1",
            (item_id,),
        )
        ensure(linked is None, "REFERENCE_EXISTS", "存在关联数据，无法删除。")
        execute(conn, f"DELETE FROM {table} WHERE {key}=%s", (item_id,))
