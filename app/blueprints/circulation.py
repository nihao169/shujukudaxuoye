from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.forms import EmptyForm
from app.services.circulation_service import renew_borrow
from app.services.query_service import list_data

from .helpers import current_page, validated

bp = Blueprint("circulation", __name__)


def listing(kind, title):
    return render_template(
        "circulation/list.html",
        kind=kind,
        title=title,
        data=list_data(kind, current_user, request.args, current_page()),
    )


@bp.get("/borrow-records")
@login_required
def records():
    return listing("records", "借阅记录")


@bp.get("/overdue")
@login_required
def overdue():
    return listing("overdue", "当前逾期")


@bp.get("/fines")
@login_required
def fines():
    return listing("fines", "罚金记录")


@bp.post("/borrow-records/<int:record_id>/renew")
@login_required
def renew(record_id):
    validated(EmptyForm())
    result = renew_borrow(current_user, record_id)
    flash(f"续借成功，应还日期已顺延至 {result['due_date']}。", "success")
    return redirect(url_for("circulation.records"), code=303)
