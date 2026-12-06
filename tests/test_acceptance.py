"""实机测试手册补充：真实 MySQL + HTTP 表单、独立会话及只读状态断言。"""

import re
from datetime import timedelta
from html import unescape

import pytest
from werkzeug.security import check_password_hash

from app import create_app
from app.db import get_db
from app.repositories.base import all_rows
from scripts.verify_invariants import check_invariants

from .conftest import TODAY, login


def query(app, sql, args=()):
    with app.app_context():
        return all_rows(get_db(), sql, args)


def post(client, path, data=None, expected=303):
    response = client.post(path, data=data or {})
    assert response.status_code == expected, (path, response.get_data(as_text=True))
    return response


def book():
    return dict(book_id="QA_BOOK01", title="QA实机验收图书", author="QA测试作者",
                category_id="", description="本轮实机测试专用。")


def test_manual_sequence_with_real_csrf(app):
    """完整 QA 工作流；写入全部走开启 CSRF 的 HTTP 接口。"""
    app.config["WTF_CSRF_ENABLED"] = True

    def session(user="admin", password="Library123!"):
        c = app.test_client()
        page = c.get("/auth/login").get_data(as_text=True)
        token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', page)[1]
        post(c, "/auth/login", dict(user_id=user, password=password, csrf_token=token))
        return c, token

    admin, at = session()

    def send(path, data=None, expected=303, client=admin, token=at):
        return post(client, path, {**(data or {}), "csrf_token": token}, expected)

    def rows(sql, args=()):
        return query(app, sql, args)

    for uid in ("qa_reader01", "qa_reader02", "qa_hold01"):
        send("/admin/users", dict(user_id=uid, name=uid, password="QaTest123!"))
    r1, t1 = session("qa_reader01", "QaTest123!")
    r2, t2 = session("qa_reader02", "QaTest123!")
    send("/admin/users", dict(user_id="qa_reader01", name="覆盖", password="Wrong123!"), 409)
    assert rows("SELECT name FROM t_user WHERE user_id='qa_reader01'")[0]["name"] == "qa_reader01"
    send("/admin/users/qa_reader02/update", dict(name="实机读者二更新", status="1"))
    assert "实机读者二更新" in r2.get("/books").get_data(as_text=True)
    send("/admin/users/qa_reader02/update", dict(name="实机读者二更新", status="0"))
    send("/admin/categories", dict(category_name="QA实机验收分类"))
    cat = rows("SELECT category_id FROM t_category WHERE category_name='QA实机验收分类'")[0]["category_id"]
    send(f"/admin/categories/{cat}/update", dict(category_name="QA实机分类更新"))
    data = book()
    data["category_id"] = str(cat)
    send("/admin/books", data)
    send("/admin/books", data, 409)
    data["description"] = "本轮实机测试更新简介。"
    send("/admin/books/QA_BOOK01/update", data)
    for i in range(1, 9):
        send("/admin/copies", dict(copy_id=f"QA_C{i:02}", barcode=f"QA{i:04}",
                                 book_id="QA_BOOK01", location=f"QA测试架{i:02}", status="0"))
    duplicate = dict(copy_id="QA_DUP", barcode="QA0001", book_id="QA_BOOK01", location="架", status="0")
    send("/admin/copies", duplicate, 409)
    duplicate.update(copy_id="QA_C01", barcode="QA_NEWBAR")
    send("/admin/copies", duplicate, 409)
    duplicate.update(copy_id="QA_MISSINGCOPY", book_id="QA_MISSING")
    send("/admin/copies", duplicate, 409)
    assert len(rows("SELECT * FROM t_book_copy WHERE book_id='QA_BOOK01'")) == 8
    for state in ("2", "0"):
        send("/admin/copies/QA_C03/update", dict(location="QA测试架03更新", status=state))
        if state == "2":
            send("/admin/borrows", dict(user_id="qa_reader02", barcode="QA0003"), 409)
    send("/admin/copies/QA_C03/update", dict(location="架", status="1"), 409)
    for filters, found in [({"title": " 实机验收 "}, True),
                           ({"title": "实机验收", "author": "QA测试"}, True),
                           ({"title": "实机验收", "author": "绝不匹配作者"}, False)]:
        body = r1.get("/books", query_string=filters).get_data(as_text=True)
        assert ("QA实机验收图书" in body) == found
    assert r1.get("/books/QA_MISSING").status_code == 404
    send("/admin/borrows", dict(user_id="qa_reader01", barcode="QA0001"))
    record = rows("SELECT * FROM t_borrow_record WHERE copy_id='QA_C01'")[0]
    rid = record["record_id"]
    assert record["borrow_date"] == TODAY and record["due_date"] == TODAY + timedelta(days=30)
    for uid in ("qa_reader01", "qa_reader02"):
        send("/admin/borrows", dict(user_id=uid, barcode="QA0001"), 409)
    for state in ("0", "2"):
        send("/admin/copies/QA_C01/update", dict(location="架", status=state), 409)
    send("/admin/copies/QA_C01/update", dict(location="新架", status="1"))
    send(f"/borrow-records/{rid}/renew", client=r1, token=t1)
    send(f"/borrow-records/{rid}/renew", expected=409, client=r1, token=t1)
    send(f"/borrow-records/{rid}/renew", expected=404, client=r2, token=t2)
    assert "QA0001" not in r2.get("/borrow-records?user_id=qa_reader01").get_data(as_text=True)
    assert rows("SELECT due_date,renew_count FROM t_borrow_record WHERE record_id=%s", (rid,))[0] == dict(due_date=TODAY + timedelta(days=60), renew_count=1)
    send("/admin/returns", dict(barcode="QA0001"))
    send("/admin/returns", dict(barcode="QA0001"), 409)
    send(f"/borrow-records/{rid}/renew", expected=409, client=r1, token=t1)
    assert not rows("SELECT * FROM t_fine_record WHERE record_id=%s", (rid,))
    send("/admin/borrows", dict(user_id="qa_hold01", barcode="QA0002"))
    send("/admin/users/qa_hold01/update", dict(name="挂起验收读者", status="1"))
    hold, ht = session("qa_hold01", "QaTest123!")
    send("/admin/borrows", dict(user_id="qa_hold01", barcode="QA0003"), 409)
    hid = rows("SELECT record_id FROM t_borrow_record WHERE copy_id='QA_C02'")[0]["record_id"]
    send(f"/borrow-records/{hid}/renew", client=hold, token=ht)
    send("/admin/returns", dict(barcode="QA0002"))
    send("/admin/users/qa_hold01/update", dict(name="挂起验收读者", status="0"))
    for i in range(4, 9):
        send("/admin/borrows", dict(user_id="qa_reader01", barcode=f"QA{i:04}"))
    send("/admin/borrows", dict(user_id="qa_reader01", barcode="QA0001"), 409)
    send("/admin/returns", dict(barcode="QA0004"))
    send("/admin/borrows", dict(user_id="qa_reader01", barcode="QA0001"))
    for i in (5, 6, 7, 8, 1):
        send("/admin/returns", dict(barcode=f"QA{i:04}"))
    assert not rows("SELECT * FROM t_borrow_record WHERE user_id LIKE %s AND status=0", ("qa%",))
    for state in ("", "0", "1"):
        assert admin.get("/borrow-records", query_string=dict(user_id="qa_reader01", status=state)).status_code == 200
    assert "暂无" in admin.get("/borrow-records?user_id=qa_missing").get_data(as_text=True)
    before = rows("SELECT * FROM t_fine_record")
    for _ in range(2):
        assert "LIB0003" in admin.get("/overdue?user_id=r002").get_data(as_text=True)
    assert rows("SELECT * FROM t_fine_record") == before
    send("/admin/returns", dict(barcode="LIB0003"))
    fine = rows("SELECT * FROM t_fine_record WHERE record_id=2")[0]
    assert str(fine["amount"]) == "0.30" and fine["overdue_days"] == 3
    send("/admin/returns", dict(barcode="LIB0003"), 409)
    assert "LIB0003" not in admin.get("/overdue?user_id=r002").get_data(as_text=True)
    for _ in range(2):
        send(f"/admin/fines/{fine['fine_id']}/pay")
    assert rows("SELECT * FROM t_fine_record WHERE record_id=2")[0] == {**fine, "is_paid": 1}
    # r003 有未缴罚金，仍然允许正常借还。
    send("/admin/borrows", dict(user_id="r003", barcode="QA0003"))
    send("/admin/returns", dict(barcode="QA0003"))
    for path in (f"/admin/categories/{cat}/delete", "/admin/books/QA_BOOK01/delete", "/admin/copies/QA_C01/delete"):
        send(path, expected=409)
    send("/admin/categories", dict(category_name="QA待删分类"))
    dc = rows("SELECT category_id FROM t_category WHERE category_name='QA待删分类'")[0]["category_id"]
    deletebook = {**book(), "book_id": "QA_DELETEBOOK", "category_id": str(dc)}
    send("/admin/books", deletebook)
    send("/admin/copies", dict(copy_id="QA_DELETECOPY", barcode="QA_DELETEBAR", book_id="QA_DELETEBOOK", location="架", status="0"))
    for path in ("/admin/copies/QA_DELETECOPY/delete", "/admin/books/QA_DELETEBOOK/delete", f"/admin/categories/{dc}/delete"):
        send(path)
    for user in rows("SELECT password FROM t_user WHERE user_id LIKE %s", ("qa%",)):
        assert check_password_hash(user["password"], "QaTest123!")
    # 新建应用实例模拟进程重启后的连接与会话恢复，数据仍保留。
    fresh = create_app(dict(app.config))
    fresh.config["WTF_CSRF_ENABLED"] = False
    fc = fresh.test_client()
    assert login(fc).status_code == 303
    assert "QA实机验收图书" in fc.get("/books/QA_BOOK01").get_data(as_text=True)
    with fresh.app_context():
        assert not any(check_invariants(get_db()).values())
    for c, token in ((admin, at), (r1, t1), (r2, t2), (hold, ht)):
        post(c, "/auth/logout", dict(csrf_token=token))


@pytest.mark.parametrize("kind,field,size", [
    ("users", "user_id", 20), ("users", "name", 20),
    ("categories", "category_name", 50), ("books", "title", 100),
    ("books", "author", 50), ("books", "description", 5000),
    ("copies", "copy_id", 20), ("copies", "barcode", 30),
    ("copies", "location", 50),
])
@pytest.mark.parametrize("extra", [0, 1])
def test_documented_field_limits(client, kind, field, size, extra):
    login(client)
    data = {
        "users": dict(user_id="QA_BOUND", name="边界", password="QaTest123!"),
        "categories": dict(category_name="QA边界"),
        "books": book(),
        "copies": dict(copy_id="QA_BOUND", barcode="QA_BOUND", book_id="B001", location="架", status="0"),
    }[kind]
    data[field] = "A" * (size + extra)
    post(client, f"/admin/{kind}", data, 400 if extra else 303)


@pytest.mark.parametrize("password,expected", [("A"*7,400), ("A"*8,303), ("A"*128,303), ("A"*129,400)])
def test_password_limits(client, password, expected):
    login(client)
    post(client, "/admin/users", dict(user_id="qa_boundary", name="边界", password=password), expected)


@pytest.mark.parametrize("path,data", [
    ("/admin/users", dict(user_id="中文", name="姓名", password="QaTest123!")),
    ("/admin/users", dict(user_id="qa space", name="姓名", password="QaTest123!")),
    ("/admin/users", dict(user_id="qa_empty", name="   ", password="QaTest123!")),
    ("/admin/books", {**book(), "title":"   "}),
    ("/admin/books", {**book(), "author":""}),
    ("/admin/books", {**book(), "book_id":"BAD ID"}),
    ("/admin/copies", dict(copy_id="QA_C", barcode="QA_BAR", book_id="B001", location="   ", status="0")),
    ("/admin/categories", dict(category_name="   ")),
])
def test_invalid_fields(client, path, data):
    login(client)
    post(client, path, data, 400)


def test_filtered_pagination_and_empty_book(client, app):
    login(client)
    for i in range(21):
        post(client, "/admin/books", {**book(), "book_id":f"QA_PAGE{i:02}", "title":f"分页测试{i:02}"})
    first = client.get("/books?title=分页测试").get_data(as_text=True)
    second = client.get("/books?title=分页测试&page=2").get_data(as_text=True)
    ids = lambda text: set(re.findall(r'href="/books/(QA_PAGE\d+)"', text))
    assert len(ids(first)) == 20 and len(ids(second)) == 1
    assert not ids(first) & ids(second)
    assert len(ids(first) | ids(second)) == 21
    assert 'title=%E5%88%86%E9%A1%B5%E6%B5%8B%E8%AF%95' in unescape(first)
    next_url = unescape(re.search(r'href="([^"]+)">下一页</a>', first)[1])
    previous_url = unescape(re.search(r'href="([^"]+)">上一页</a>', second)[1])
    assert ids(client.get(next_url).get_data(as_text=True)) == ids(second)
    assert ids(client.get(previous_url).get_data(as_text=True)) == ids(first)


def test_unclassified_empty_book_and_delete(client):
    login(client)
    post(client, "/admin/books", {**book(), "book_id": "QA_PAGE00", "description": ""})
    listing = client.get("/books?title=QA实机验收").get_data(as_text=True)
    assert "未分类" in listing and "0 本可借" in listing
    detail = client.get("/books/QA_PAGE00").get_data(as_text=True)
    assert "尚未登记副本" in detail
    post(client, "/admin/books/QA_PAGE00/delete")
    assert client.get("/books/QA_PAGE00").status_code == 404


@pytest.mark.parametrize("editing", [False, True], ids=["create", "update"])
@pytest.mark.parametrize(
    "description,expected",
    [("", 303), (" " * 5000, 303), (" " * 5001, 400),
     ("\t" * 5001, 400), ("\u3000" * 5001, 400)],
    ids=["empty", "spaces-at-limit", "spaces-over-limit", "tabs-over-limit", "unicode-spaces-over-limit"],
)
def test_optional_description_whitespace_limit(client, app, editing, description, expected):
    login(client)
    path = "/admin/books"
    if editing:
        post(client, path, book())
        path += "/QA_BOOK01/update"
    post(client, path, {**book(), "description": description}, expected)
    saved = query(app, "SELECT description FROM t_book WHERE book_id=%s", ("QA_BOOK01",))
    if expected == 303:
        assert saved[0]["description"] == description
    elif editing:
        assert saved[0]["description"] == book()["description"]
    else:
        assert not saved


@pytest.mark.parametrize("path", ["/books", "/admin/books", "/admin/users", "/borrow-records", "/overdue", "/fines"])
def test_pagination_second_page_does_not_crash(client, path):
    login(client)
    response = client.get(path, query_string={"page": 2})
    assert response.status_code == 200, (path, response.get_data(as_text=True))


def test_authentication_scope_and_missing_inputs(app):
    anon = app.test_client()
    for path in ("/books", "/borrow-records", "/overdue", "/fines", "/admin/users"):
        assert anon.get(path).status_code == 302
    for data in ({}, {"user_id": "admin"}, {"password": "Library123!"}):
        post(anon, "/auth/login", data, 400)
    messages = []
    for uid in ("admin", "qa_missing"):
        response = post(anon, "/auth/login", dict(user_id=uid, password="bad"), 400)
        assert "账号或密码" in response.get_data(as_text=True)
        messages.append(response.data)
    assert messages[0] == messages[1]
    admin, r1, r2 = [app.test_client() for _ in range(3)]
    for c, uid in ((admin, "admin"), (r1, "r001"), (r2, "r002")):
        assert login(c, uid).status_code == 303
    for path in ("/admin/users", "/admin/books", "/admin/categories", "/admin/circulation"):
        assert r1.get(path).status_code == 403
    for path in ("/borrow-records", "/overdue", "/fines"):
        assert "LIB0003" not in r1.get(path + "?user_id=r002").get_data(as_text=True)
    assert "LIB0003" in r2.get("/overdue").get_data(as_text=True)
    assert "管理员" in admin.get("/books").get_data(as_text=True)
    assert "读者" in r1.get("/books").get_data(as_text=True)
    for data, expected in ((dict(user_id="r001", barcode="QA_MISSING"), 404),
                           (dict(user_id="qa_missing", barcode="LIB0001"), 404),
                           (dict(user_id="", barcode="LIB0001"), 400),
                           (dict(user_id="r001", barcode=""), 400)):
        post(admin, "/admin/borrows", data, expected)
    for barcode, expected in (("LIB0001", 409), ("QA_MISSING", 404), ("", 400)):
        post(admin, "/admin/returns", dict(barcode=barcode), expected)
    for path in ("/fines?is_paid=0", "/fines?is_paid=1", "/fines", "/books?author=王珊"):
        assert admin.get(path).status_code == 200
    post(admin, "/auth/logout")
    assert admin.get("/admin/users").status_code == 302
