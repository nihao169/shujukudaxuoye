from functools import wraps

from flask import request
from flask_login import current_user, login_required

from app.domain import BusinessError, require_admin


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        require_admin(current_user)
        return view(*args, **kwargs)

    return wrapped


def validated(form):
    if not form.validate_on_submit():
        message = "；".join(
            f"{form[name].label.text}：{', '.join(errors)}"
            for name, errors in form.errors.items()
        )
        raise BusinessError("BAD_FORM", message or "表单内容无效。", 400)
    return {
        name: field.data for name, field in form._fields.items() if name != "csrf_token"
    }


def current_page():
    return request.args.get("page", "1")
