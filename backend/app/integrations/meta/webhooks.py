"""Meta webhook signature verification and payload parsing (pure functions)."""

from dataclasses import dataclass
from datetime import UTC, datetime

from app.core.security import constant_time_equals, hmac_sha256_hex


def verify_signature(raw_body: bytes, header_value: str | None, app_secret: str) -> bool:
    """X-Hub-Signature-256: sha256=<hex HMAC-SHA256(raw body, app secret)>. Constant-time compare."""
    if not header_value or not header_value.startswith("sha256="):
        return False
    expected = hmac_sha256_hex(app_secret, raw_body)
    return constant_time_equals(expected, header_value.removeprefix("sha256="))


def sign(raw_body: bytes, app_secret: str) -> str:
    """Produce a valid signature header (used by tests and the dev simulator)."""
    return "sha256=" + hmac_sha256_hex(app_secret, raw_body)


@dataclass(frozen=True)
class ParsedComment:
    ig_account_id: str  # entry.id: the professional account that received the comment
    comment_id: str
    media_id: str
    commenter_id: str | None
    commenter_username: str | None
    text: str | None
    parent_id: str | None
    created_at: datetime | None


def parse_comment_changes(payload: dict) -> list[ParsedComment]:
    """Extract `comments` changes from an Instagram webhook body. Ignores unrelated fields."""
    if payload.get("object") != "instagram":
        return []
    out: list[ParsedComment] = []
    for entry in payload.get("entry") or []:
        account_id = str(entry.get("id") or "")
        entry_time = entry.get("time")
        for change in entry.get("changes") or []:
            if change.get("field") != "comments":
                continue
            v = change.get("value") or {}
            comment_id = v.get("id")
            media_id = (v.get("media") or {}).get("id")
            if not (account_id and comment_id and media_id):
                continue
            sender = v.get("from") or {}
            created = None
            if isinstance(entry_time, int | float):
                # Meta sends seconds; tolerate milliseconds.
                ts = entry_time / 1000 if entry_time > 10**11 else entry_time
                created = datetime.fromtimestamp(ts, UTC)
            out.append(
                ParsedComment(
                    ig_account_id=account_id,
                    comment_id=str(comment_id),
                    media_id=str(media_id),
                    commenter_id=str(sender["id"]) if sender.get("id") else None,
                    commenter_username=sender.get("username"),
                    text=v.get("text"),
                    parent_id=str(v["parent_id"]) if v.get("parent_id") else None,
                    created_at=created,
                )
            )
    return out


def build_comment_payload(
    account_id: str,
    media_id: str,
    comment_id: str,
    commenter_id: str,
    username: str,
    text: str,
    time: int | None = None,
) -> dict:
    """Build a payload shaped like Meta's Business Login `comments` webhook (tests / simulator)."""
    return {
        "object": "instagram",
        "entry": [
            {
                "id": account_id,
                "time": time if time is not None else int(datetime.now(UTC).timestamp()),
                "changes": [
                    {
                        "field": "comments",
                        "value": {
                            "id": comment_id,
                            "from": {"id": commenter_id, "username": username},
                            "text": text,
                            "media": {"id": media_id, "media_product_type": "REELS"},
                        },
                    }
                ],
            }
        ],
    }
