from flask import Blueprint, redirect, render_template, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.forms import EmptyForm, LoginForm
from app.services.auth_service import authenticate

from .helpers import validated

bp = Blueprint("auth", __name__, url_prefix="/auth")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("books.index"))
    form = LoginForm()
    if form.is_submitted():
        data = validated(form)
        login_user(authenticate(**data))
        return redirect(url_for("books.index"), code=303)
    return render_template("auth/login.html", form=form)


@bp.post("/logout")
@login_required
def logout():
    validated(EmptyForm())
    logout_user()
    return redirect(url_for("auth.login"), code=303)
