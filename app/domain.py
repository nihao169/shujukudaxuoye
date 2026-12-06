from dataclasses import dataclass

from flask_login import UserMixin


class BusinessError(Exception):
    def __init__(self, code, message, status=409):
        self.code, self.message, self.status = code, message, status
        super().__init__(message)


@dataclass
class User(UserMixin):
    user_id: str
    name: str
    role: int
    status: int

    def get_id(self):
        return self.user_id

    @property
    def is_admin(self):
        return self.role == 1


def require_admin(actor):
    if not actor.is_authenticated or not actor.is_admin:
        raise BusinessError("FORBIDDEN", "此操作仅限管理员。", 403)


def require_found(row):
    if row is None:
        raise BusinessError("NOT_FOUND", "没有找到对应记录。", 404)
    return row


def ensure(condition, code, message, status=409):
    if not condition:
        raise BusinessError(code, message, status)
