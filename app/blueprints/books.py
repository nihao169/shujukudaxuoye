from flask import Blueprint, render_template, request
from flask_login import login_required

from app.services import query_service as queries

from .helpers import current_page

bp = Blueprint("books", __name__)


@bp.get("/books")
@login_required
def index():
    return render_template(
        "books/index.html",
        title="馆藏检索",
        data=queries.search_books(request.args, current_page()),
    )


@bp.get("/books/<book_id>")
@login_required
def detail(book_id):
    return render_template(
        "books/detail.html", title="图书详情", book=queries.book_detail(book_id)
    )
