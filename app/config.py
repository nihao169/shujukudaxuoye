import os
from decimal import Decimal

BORROW_LIMIT = 5
BORROW_DAYS = 30
RENEW_LIMIT = 1
DAILY_FINE = Decimal("0.10")
MAX_FINE = Decimal("999.99")
PAGE_SIZE = 20


def configuration():
    return {
        "SECRET_KEY": os.environ.get("SECRET_KEY"),
        "DB_HOST": os.environ.get("DB_HOST", "127.0.0.1"),
        "DB_PORT": int(os.environ.get("DB_PORT", "3306")),
        "DB_NAME": os.environ.get("DB_NAME", "library_demo"),
        "DB_USER": os.environ.get("DB_USER", "library_app"),
        "DB_PASSWORD": os.environ.get("DB_PASSWORD", ""),
        "APP_TIMEZONE": os.environ.get("APP_TIMEZONE", "Asia/Shanghai"),
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": os.environ.get("COOKIE_SECURE") == "1",
        "MAX_CONTENT_LENGTH": 1024 * 1024,
    }
