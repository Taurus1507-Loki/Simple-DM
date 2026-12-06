"""Operational switches stored in the DB (admin-editable, no redeploy needed)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PlatformSetting

DEFAULTS: dict[str, dict] = {
    "sending_enabled": {"enabled": True},  # global kill switch for all outgoing Meta calls
    "registration_enabled": {"enabled": True},
}


def get_setting(db: Session, key: str) -> dict:
    row = db.scalar(select(PlatformSetting).where(PlatformSetting.key == key))
    return row.value if row else DEFAULTS.get(key, {})


def set_setting(db: Session, key: str, value: dict) -> None:
    row = db.scalar(select(PlatformSetting).where(PlatformSetting.key == key))
    if row:
        row.value = value
    else:
        db.add(PlatformSetting(key=key, value=value))
    db.flush()


def is_enabled(db: Session, key: str) -> bool:
    return bool(get_setting(db, key).get("enabled", True))
