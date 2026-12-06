from werkzeug.security import check_password_hash

from app.db import get_db
from app.domain import BusinessError, User
from app.repositories.user_repository import find_user


def load_user(user_id):
    row = find_user(get_db(), user_id)
    return (
        User(row["user_id"], row["name"], row["role"], row["status"]) if row else None
    )


def authenticate(user_id, password):
    row = find_user(get_db(), user_id)
    if row is None or not check_password_hash(row["password"], password):
        raise BusinessError("BAD_CREDENTIALS", "账号或密码错误。", 400)
    # 挂起只限制新增借阅，UserMixin.is_active 保持 True。
    return User(row["user_id"], row["name"], row["role"], row["status"])
