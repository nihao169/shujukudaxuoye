from .base import execute, insert, one


def lock_copy_by_barcode(conn, barcode):
    return one(
        conn, "SELECT * FROM t_book_copy WHERE barcode=%s FOR UPDATE", (barcode,)
    )


def lock_copy(conn, copy_id):
    return one(
        conn, "SELECT * FROM t_book_copy WHERE copy_id=%s FOR UPDATE", (copy_id,)
    )


def lock_record(conn, record_id):
    return one(
        conn,
        "SELECT * FROM t_borrow_record WHERE record_id=%s FOR UPDATE",
        (record_id,),
    )


def active_record(conn, copy_id, locking=False):
    sql = "SELECT * FROM t_borrow_record WHERE copy_id=%s AND status=0 AND return_date IS NULL"
    return one(conn, sql + (" FOR UPDATE" if locking else ""), (copy_id,))


def create_record(conn, user_id, copy_id, today, due):
    return insert(
        conn,
        """INSERT INTO t_borrow_record
        (user_id,copy_id,borrow_date,due_date) VALUES (%s,%s,%s,%s)""",
        (user_id, copy_id, today, due),
    )


def change_copy_state(conn, copy_id, before, after):
    return execute(
        conn,
        "UPDATE t_book_copy SET status=%s WHERE copy_id=%s AND status=%s",
        (after, copy_id, before),
    )
