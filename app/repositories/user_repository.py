from .base import one


def find_user(conn, user_id):
    return one(conn, "SELECT * FROM t_user WHERE user_id=%s", (user_id,))


def lock_user(conn, user_id):
    return one(conn, "SELECT * FROM t_user WHERE user_id=%s FOR UPDATE", (user_id,))
