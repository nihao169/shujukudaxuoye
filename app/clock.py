from datetime import datetime
from zoneinfo import ZoneInfo

from flask import current_app


def today():
    override = current_app.config.get("TODAY_PROVIDER")
    if override is not None:
        return override()
    return datetime.now(ZoneInfo(current_app.config["APP_TIMEZONE"])).date()
