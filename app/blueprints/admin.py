from flask import Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user

from app import forms
from app.db import get_db
from app.repositories.catalog_repository import categories
from app.services import catalog_service as catalog
from app.services import circulation_service as circulation
from app.services import query_service as queries

from .helpers import admin_required, current_page, validated

bp = Blueprint("admin", __name__, url_prefix="/admin")


def book_form(cls, **kwargs):
    form = cls(**kwargs)
    form.category_id.choices = [("", "未分类")] + [
        (str(x["category_id"]), x["category_name"]) for x in categories(get_db())
    ]
    return form


def done(message, endpoint, **kwargs):
    flash(message, "success")
    return redirect(url_for(endpoint, **kwargs), code=303)


@bp.get("/users")
@admin_required
def users():
    return render_template(
        "admin/users.html",
        title="读者管理",
        form=forms.ReaderForm(),
        data=catalog.list_readers(current_user, current_page()),
    )


@bp.post("/users")
@admin_required
def create_user():
    catalog.create_reader(current_user, validated(forms.ReaderForm()))
    return done("读者账号已创建。", "admin.users")


@bp.post("/users/<user_id>/update")
@admin_required
def update_user(user_id):
    catalog.update_reader(current_user, user_id, validated(forms.ReaderUpdateForm()))
    return done("读者资料已更新。", "admin.users")


@bp.get("/categories")
@admin_required
def category_list():
    # 单层分类数据规模很小，管理页一次展示全部分类。
    return render_template(
        "admin/categories.html",
        title="分类管理",
        form=forms.CategoryForm(),
        rows=categories(get_db()),
    )


@bp.get("/books")
@admin_required
def books():
    return render_template(
        "admin/books.html",
        title="馆藏管理",
        form=book_form(forms.BookForm),
        data=queries.search_books({}, current_page()),
    )


@bp.get("/books/<book_id>/edit")
@admin_required
def edit_book(book_id):
    book = queries.book_detail(book_id)
    values = dict(book)
    values["category_id"] = (
        str(book["category_id"]) if book["category_id"] is not None else ""
    )
    return render_template(
        "admin/book_edit.html",
        title="编辑图书与副本",
        book=book,
        form=book_form(forms.BookUpdateForm, data=values),
        copy_form=forms.CopyForm(data={"book_id": book_id, "status": "0"}),
    )


def catalog_action(kind, operation):
    @admin_required
    def action(item_id=None):
        if operation == "delete":
            validated(forms.EmptyForm())
            catalog.delete_catalog(current_user, kind, item_id)
        else:
            classes = {
                "categories": (forms.CategoryForm, forms.CategoryForm),
                "books": (forms.BookForm, forms.BookUpdateForm),
                "copies": (forms.CopyForm, forms.CopyUpdateForm),
            }
            cls = classes[kind][item_id is not None]
            form = book_form(cls) if kind == "books" else cls()
            catalog.save_catalog(current_user, kind, validated(form), item_id)
        return done(
            "馆藏资料已保存。" if operation != "delete" else "记录已删除。",
            "admin.category_list" if kind == "categories" else "admin.books",
        )

    return action


for _kind in ("categories", "books", "copies"):
    _id = "<int:item_id>" if _kind == "categories" else "<item_id>"
    for _operation, _path in [
        ("create", ""),
        ("update", f"/{_id}/update"),
        ("delete", f"/{_id}/delete"),
    ]:
        bp.add_url_rule(
            "/" + _kind + _path,
            endpoint=f"{_kind}_{_operation}",
            view_func=catalog_action(_kind, _operation),
            methods=["POST"],
        )


@bp.get("/circulation")
@admin_required
def desk():
    return render_template(
        "admin/desk.html",
        title="借还办理",
        borrow_form=forms.BorrowForm(),
        return_form=forms.ReturnForm(),
    )


@bp.post("/borrows")
@admin_required
def borrow():
    result = circulation.borrow_book(current_user, **validated(forms.BorrowForm()))
    return done(
        f"借书成功：{result['reader']} 借阅《{result['title']}》，记录 #{result['record_id']}，应还日期 {result['due_date']}。",
        "admin.desk",
    )


@bp.post("/returns")
@admin_required
def return_copy():
    result = circulation.return_book(current_user, **validated(forms.ReturnForm()))
    return done(
        f"归还成功：{result['reader']} 归还《{result['title']}》，逾期 {result['overdue_days']} 天，罚金 {result['amount']:.2f} 元。",
        "admin.desk",
    )


@bp.post("/fines/<int:fine_id>/pay")
@admin_required
def pay(fine_id):
    validated(forms.EmptyForm())
    circulation.mark_fine_paid(current_user, fine_id)
    return done("该罚金已标记为线下缴清。", "circulation.fines")
