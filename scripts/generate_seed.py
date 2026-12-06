"""生成演示 SQL；直接运行会更新 sql/02_seed.sql，不连接数据库。"""

from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from pymysql.converters import escape_item
from werkzeug.security import generate_password_hash

ROOT = Path(__file__).resolve().parents[1]
DEMO_PASSWORD = "Library123!"


def seed_sql(today=None):
    today = today or datetime.now(ZoneInfo("Asia/Shanghai")).date()
    statements = [
        "-- 仅演示账号，全部密码为 Library123!；请勿用于真实部署。",
        "START TRANSACTION;",
    ]

    def add(table, fields, values):
        escaped = ",".join(escape_item(value, "utf8mb4") for value in values)
        statements.append(
            f"INSERT INTO {table} ({','.join(fields)}) VALUES ({escaped});"
        )

    for user_id, name, role, status in [
        ("admin", "图书管理员", 1, 0),
        ("r001", "林同学", 0, 0),
        ("r002", "陈同学", 0, 0),
        ("r003", "周同学", 0, 0),
        ("r004", "吴同学", 0, 1),
    ]:
        add(
            "t_user",
            ["user_id", "password", "name", "role", "status"],
            [user_id, generate_password_hash(DEMO_PASSWORD), name, role, status],
        )
    for i, name in enumerate(["计算机", "文学", "历史", "科学"], 1):
        add("t_category", ["category_id", "category_name"], [i, name])
    books = [
        ("数据库系统概论", "王珊、萨师煊", 1),
        ("Python 编程：从入门到实践", "埃里克·马瑟斯", 1),
        ("活着", "余华", 2),
        ("平凡的世界", "路遥", 2),
        ("乡土中国", "费孝通", 3),
        ("万历十五年", "黄仁宇", 3),
        ("时间简史", "史蒂芬·霍金", 4),
        ("算法图解", "Aditya Bhargava", 1),
        ("朝花夕拾", "鲁迅", 2),
        ("人类简史", "尤瓦尔·赫拉利", 3),
    ]
    for i, (title, author, category) in enumerate(books, 1):
        add(
            "t_book",
            ["book_id", "title", "author", "category_id", "description"],
            [
                f"B{i:03}",
                title,
                author,
                category,
                f"《{title}》馆藏演示书目。欢迎在图书馆阅读与借阅。",
            ],
        )
    for i in range(1, 16):
        book = (i + 1) // 2 if i <= 10 else i - 5
        state = 1 if i in (2, 3, 4) else 2 if i == 6 else 0
        add(
            "t_book_copy",
            ["copy_id", "barcode", "book_id", "location", "status"],
            [
                f"C{i:03}",
                f"LIB{i:04}",
                f"B{book:03}",
                f"{1 + (i % 2)} 楼 · {book:02} 号书架",
                state,
            ],
        )
    for rid, uid, cid, due_offset, renew, returned in [
        (1, "r001", "C002", 10, 0, False),
        (2, "r002", "C003", -3, 0, False),
        (3, "r001", "C004", 20, 1, False),
        (4, "r003", "C005", -5, 0, True),
    ]:
        due = today + timedelta(days=due_offset)
        borrow = due - timedelta(days=60 if renew else 30)
        add(
            "t_borrow_record",
            [
                "record_id",
                "user_id",
                "copy_id",
                "borrow_date",
                "due_date",
                "return_date",
                "renew_count",
                "status",
            ],
            [
                rid,
                uid,
                cid,
                borrow,
                due,
                today - timedelta(days=2) if returned else None,
                renew,
                1 if returned else 0,
            ],
        )
    add(
        "t_fine_record",
        ["record_id", "overdue_days", "amount", "is_paid"],
        [4, 3, Decimal("0.30"), 0],
    )
    statements.append("COMMIT;")
    return "\n".join(statements) + "\n"


if __name__ == "__main__":
    target = ROOT / "sql/02_seed.sql"
    target.write_text(seed_sql(), encoding="utf-8")
    print("已生成 sql/02_seed.sql；演示日期基准为今天。")
