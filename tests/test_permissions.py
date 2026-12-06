import re

import pytest

from app.db import get_db
from app.repositories.base import one

from .conftest import login


def test_login_and_logout(client):
    assert client.get("/borrow-records").status_code == 302
    assert (
        client.post(
            "/auth/login", data={"user_id": "admin", "password": "bad"}
        ).status_code
        == 400
    )
    assert login(client).status_code == 303
    assert client.post("/auth/logout").status_code == 303
    assert client.get("/books").status_code == 302


@pytest.mark.parametrize(
    "path",
    [
        "/books",
        "/books/B001",
        "/borrow-records",
        "/overdue",
        "/fines",
        "/admin/users",
        "/admin/categories",
        "/admin/books",
        "/admin/books/B001/edit",
        "/admin/circulation",
    ],
)
def test_pages_render(client, path):
    login(client)
    response = client.get(path)
    assert response.status_code == 200, response.get_data(as_text=True)


def test_reader_scope(client):
    login(client, "r001")
    body = client.get("/borrow-records?user_id=r002").get_data(as_text=True)
    assert "LIB0002" in body and "LIB0003" not in body
    assert client.post("/borrow-records/2/renew").status_code == 404
    assert client.get("/admin/users").status_code == 403
    assert (
        client.post(
            "/admin/borrows", data={"user_id": "r001", "barcode": "LIB0001"}
        ).status_code
        == 403
    )


def test_csrf_real_session(app):
    app.config["WTF_CSRF_ENABLED"] = True
    client = app.test_client()
    body = client.get("/auth/login").get_data(as_text=True)
    token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', body).group(1)
    assert (
        client.post(
            "/auth/login", data={"user_id": "admin", "password": "Library123!"}
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/auth/login",
            data={"user_id": "admin", "password": "Library123!", "csrf_token": token},
        ).status_code
        == 303
    )
    assert client.post("/admin/returns", data={"barcode": "LIB0003"}).status_code == 400


def test_suspended_can_login(client):
    assert login(client, "r004").status_code == 303
    assert client.get("/borrow-records").status_code == 200


def test_search_literal_and_and(client):
    login(client)
    assert "数据库系统概论" in client.get("/books?title=数据库&author=王珊").get_data(
        as_text=True
    )
    assert "数据库系统概论" not in client.get(
        "/books?title=数据库&author=余华"
    ).get_data(as_text=True)
    for text in ["%", "_", "' OR 1=1 --"]:
        body = client.get("/books", query_string={"title": text}).get_data(as_text=True)
        assert "共 0 种图书" in body


@pytest.mark.parametrize(
    "path",
    ["/books?page=0", "/books?page=no", "/fines?is_paid=8", "/borrow-records?status=9"],
)
def test_bad_filters(client, path):
    login(client)
    assert client.get(path).status_code == 400


def test_crud_validation_and_references(client, app):
    login(client)
    assert (
        client.post("/admin/categories", data={"category_name": "新分类"}).status_code
        == 303
    )
    with app.app_context():
        cat = one(
            get_db(), "SELECT category_id FROM t_category WHERE category_name='新分类'"
        )["category_id"]
    assert (
        client.post(
            f"/admin/categories/{cat}/update", data={"category_name": "改名分类"}
        ).status_code
        == 303
    )
    book = {
        "book_id": "NEW",
        "title": "测试书",
        "author": "作者",
        "category_id": str(cat),
        "description": "<script>alert(1)</script>",
    }
    assert client.post("/admin/books", data=book).status_code == 303
    assert client.post("/admin/books", data=book).status_code == 409
    body = client.get("/books/NEW").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in body and "&lt;script&gt;" in body
    assert client.post(f"/admin/categories/{cat}/delete").status_code == 409
    copy = {
        "copy_id": "NEWC",
        "barcode": "NEWBAR",
        "book_id": "NEW",
        "location": "一楼",
        "status": "0",
    }
    assert client.post("/admin/copies", data=copy).status_code == 303
    assert client.post("/admin/books/NEW/delete").status_code == 409
    assert (
        client.post(
            "/admin/copies/NEWC/update", data={"location": "二楼", "status": "2"}
        ).status_code
        == 303
    )
    assert client.post("/admin/copies/NEWC/delete").status_code == 303
    assert client.post("/admin/books/NEW/delete").status_code == 303
    assert client.post(f"/admin/categories/{cat}/delete").status_code == 303
    assert client.post("/admin/copies/C005/delete").status_code == 409
    assert (
        client.post("/admin/categories", data={"category_name": "   "}).status_code
        == 400
    )


def test_reader_create_and_protect_admin(client):
    login(client)
    assert (
        client.post(
            "/admin/users",
            data={
                "user_id": "new",
                "name": "新同学",
                "password": "Strong123!",
                "role": "1",
            },
        ).status_code
        == 303
    )
    assert (
        client.post(
            "/admin/users/admin/update", data={"name": "被修改", "status": "1"}
        ).status_code
        == 403
    )
    client.post("/auth/logout")
    assert (
        client.post(
            "/auth/login", data={"user_id": "new", "password": "Strong123!"}
        ).status_code
        == 303
    )
    assert client.get("/admin/users").status_code == 403


def test_post_workflow_ignores_forged_values(client, app):
    login(client)
    assert (
        client.post(
            "/admin/borrows",
            data={"user_id": "r003", "barcode": "LIB0001", "due_date": "2099-01-01"},
        ).status_code
        == 303
    )
    with app.app_context():
        assert (
            str(
                one(
                    get_db(),
                    "SELECT due_date FROM t_borrow_record WHERE copy_id='C001'",
                )["due_date"]
            )
            == "2027-01-04"
        )
    assert (
        client.post(
            "/admin/returns",
            data={"barcode": "LIB0003", "amount": "0", "return_date": "2000-01-01"},
        ).status_code
        == 303
    )
    with app.app_context():
        row = one(get_db(), "SELECT * FROM t_fine_record WHERE record_id=2")
        assert str(row["amount"]) == "0.30"


def test_database_failure_page(app, monkeypatch):
    import pymysql

    from app import db

    def unavailable(*args, **kwargs):
        raise pymysql.OperationalError(2003, "secret connection details")

    monkeypatch.setattr(db, "connect", unavailable)
    response = app.test_client().post(
        "/auth/login", data={"user_id": "admin", "password": "Library123!"}
    )
    assert response.status_code == 503 and b"secret connection" not in response.data


@pytest.mark.parametrize(
    "db_code,status", [(1217, 409), (1451, 409), (3819, 409), (1205, 503), (1213, 503)]
)
def test_database_error_translation(client, monkeypatch, db_code, status):
    import pymysql

    from app.services import catalog_service

    login(client)

    def fail(*args, **kwargs):
        raise pymysql.OperationalError(db_code, "private database details")

    monkeypatch.setattr(catalog_service, "delete_catalog", fail)
    response = client.post("/admin/categories/1/delete")
    assert response.status_code == status
    assert b"private database details" not in response.data
