from contextlib import contextmanager

import pymysql
from flask import current_app, g


def connect(config, database=None):
    return pymysql.connect(
        host=config["DB_HOST"],
        port=int(config["DB_PORT"]),
        user=config["DB_USER"],
        password=config["DB_PASSWORD"],
        database=database or config["DB_NAME"],
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
        connect_timeout=5,
        read_timeout=15,
        write_timeout=15,
        init_command="SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED",
    )


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config)
    return g.db


def close_db(error=None):
    conn = g.pop("db", None)
    if conn is not None:
        try:
            conn.rollback()
        finally:
            conn.close()


@contextmanager
def transaction():
    conn = get_db()
    conn.rollback()  # 清理 user_loader 等只读查询开启的隐式事务
    conn.begin()
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
