from .base import all_rows, one


def categories(conn):
    return all_rows(conn, "SELECT * FROM t_category ORDER BY category_id")


def book_detail(conn, book_id):
    return one(
        conn,
        """SELECT b.*,c.category_name FROM t_book b
        LEFT JOIN t_category c ON c.category_id=b.category_id WHERE b.book_id=%s""",
        (book_id,),
    )


def copies(conn, book_id):
    return all_rows(
        conn, "SELECT * FROM t_book_copy WHERE book_id=%s ORDER BY barcode", (book_id,)
    )


def escaped_like(value):
    return "%" + value.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"


def search_books(conn, title, author, offset, limit):
    where, params = [], []
    for column, value in [("b.title", title), ("b.author", author)]:
        if value:
            where.append(column + " LIKE %s ESCAPE '!'")
            params.append(escaped_like(value))
    clause = " WHERE " + " AND ".join(where) if where else ""
    total = one(conn, "SELECT COUNT(*) AS n FROM t_book b" + clause, params)["n"]
    rows = all_rows(
        conn,
        """SELECT b.*,c.category_name,COALESCE(x.available,0) AS available
        FROM t_book b LEFT JOIN t_category c ON c.category_id=b.category_id
        LEFT JOIN (SELECT book_id,SUM(status=0) AS available FROM t_book_copy GROUP BY book_id) x
        ON x.book_id=b.book_id"""
        + clause
        + " ORDER BY b.book_id LIMIT %s OFFSET %s",
        [*params, limit, offset],
    )
    for row in rows:
        row["copies"] = copies(conn, row["book_id"])
    return rows, total
