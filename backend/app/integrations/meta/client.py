"""Meta "Instagram API with Instagram Login" adapter.

`MetaClient` is the interface the rest of the app depends on. `LiveMetaClient`
talks to graph.instagram.com; `FakeMetaClient` is a clearly-labelled mock for
local development and tests (it never contacts Meta).

Endpoints verified against Meta docs on 2026-12-06 (see docs/meta-integration.md):
- authorize:       https://www.instagram.com/oauth/authorize
- short token:     POST https://api.instagram.com/oauth/access_token
- long token:      GET  https://graph.instagram.com/access_token?grant_type=ig_exchange_token
- refresh:         GET  https://graph.instagram.com/refresh_access_token?grant_type=ig_refresh_token
- private reply:   POST https://graph.instagram.com/{v}/{ig_user_id}/messages {"recipient":{"comment_id"}}
- public reply:    POST https://graph.instagram.com/{v}/{comment_id}/replies {"message"}
- subscribe:       POST https://graph.instagram.com/{v}/{ig_user_id}/subscribed_apps?subscribed_fields=comments
"""

import hashlib
import itertools
import secrets
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Protocol
from urllib.parse import urlencode

import httpx

from app.core.config import get_settings


class MetaErrorKind(StrEnum):
    RETRYABLE = "retryable"  # transient: safe to retry with backoff (request not processed)
    RATE_LIMITED = "rate_limited"  # retry after delay; reduce account rate
    AUTH = "auth"  # token expired/revoked: account needs reconnection
    PERMANENT = "permanent"  # do not retry (window expired, already replied, invalid request...)
    AMBIGUOUS = "ambiguous"  # request may or may not have been processed (timeout after send)


class MetaError(Exception):
    def __init__(
        self,
        kind: MetaErrorKind,
        message: str,
        status: int | None = None,
        code: str | None = None,
        retry_after: float | None = None,
    ):
        super().__init__(message)
        self.kind = kind
        self.status = status
        self.code = code
        self.retry_after = retry_after


@dataclass
class SendResult:
    provider_id: str


@dataclass
class TokenResult:
    access_token: str
    user_id: str | None = None
    expires_in: int | None = None
    permissions: str = ""


@dataclass
class Profile:
    ig_user_id: str
    username: str
    account_type: str | None = None
    profile_picture_url: str | None = None


@dataclass
class MediaItem:
    id: str
    caption: str | None
    media_type: str | None
    media_product_type: str | None
    permalink: str | None
    thumbnail_url: str | None
    media_url: str | None
    timestamp: datetime | None


class MetaClient(Protocol):
    is_mock: bool

    def authorize_url(self, state: str, redirect_uri: str) -> str: ...
    def exchange_code(self, code: str, redirect_uri: str) -> TokenResult: ...
    def exchange_long_lived(self, short_token: str) -> TokenResult: ...
    def refresh_token(self, token: str) -> TokenResult: ...
    def get_profile(self, token: str) -> Profile: ...
    def list_media(self, token: str, ig_user_id: str, limit: int = 25) -> list[MediaItem]: ...
    def subscribe_webhooks(self, token: str, ig_user_id: str) -> bool: ...
    def unsubscribe_webhooks(self, token: str, ig_user_id: str) -> bool: ...
    def send_private_reply(self, token: str, ig_user_id: str, comment_id: str, text: str) -> SendResult: ...
    def reply_to_comment(self, token: str, comment_id: str, text: str) -> SendResult: ...


# --------------------------------------------------------------------------- live


_RATE_LIMIT_CODES = {"4", "17", "32", "613", "80002"}
_AUTH_CODES = {"190", "102"}


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S%z").astimezone(UTC)
    except ValueError:
        return None


class LiveMetaClient:
    is_mock = False

    def __init__(self, http: httpx.Client | None = None):
        s = get_settings()
        self.s = s
        self.graph = f"https://graph.instagram.com/{s.meta_api_version}"
        self.http = http or httpx.Client(timeout=s.meta_http_timeout_seconds)

    # -- errors
    @staticmethod
    def _raise_for(resp: httpx.Response) -> None:
        if resp.is_success:
            return
        try:
            err = resp.json().get("error", {})
        except ValueError:
            err = {}
        code = str(err.get("code", "")) or None
        msg = str(err.get("message", resp.reason_phrase))[:300]
        retry_after = resp.headers.get("Retry-After")
        ra = float(retry_after) if retry_after and retry_after.isdigit() else None
        if resp.status_code == 429 or code in _RATE_LIMIT_CODES:
            raise MetaError(MetaErrorKind.RATE_LIMITED, msg, resp.status_code, code, ra)
        if resp.status_code == 401 or code in _AUTH_CODES:
            raise MetaError(MetaErrorKind.AUTH, msg, resp.status_code, code)
        if resp.status_code >= 500 or err.get("is_transient"):
            raise MetaError(MetaErrorKind.RETRYABLE, msg, resp.status_code, code, ra)
        raise MetaError(MetaErrorKind.PERMANENT, msg, resp.status_code, code)

    def _request(self, method: str, url: str, *, send: bool = False, **kw) -> dict:
        try:
            resp = self.http.request(method, url, **kw)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise MetaError(MetaErrorKind.RETRYABLE, f"connect failed: {type(exc).__name__}") from exc
        except httpx.TimeoutException as exc:
            # The request was sent but we never saw the answer: for sends this is ambiguous.
            kind = MetaErrorKind.AMBIGUOUS if send else MetaErrorKind.RETRYABLE
            raise MetaError(kind, f"timeout: {type(exc).__name__}") from exc
        except httpx.HTTPError as exc:
            kind = MetaErrorKind.AMBIGUOUS if send else MetaErrorKind.RETRYABLE
            raise MetaError(kind, f"transport error: {type(exc).__name__}") from exc
        self._raise_for(resp)
        return resp.json()

    # -- OAuth
    def authorize_url(self, state: str, redirect_uri: str) -> str:
        q = urlencode(
            {
                "client_id": self.s.meta_app_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": self.s.meta_scopes,
                "state": state,
            }
        )
        return f"https://www.instagram.com/oauth/authorize?{q}"

    def exchange_code(self, code: str, redirect_uri: str) -> TokenResult:
        data = self._request(
            "POST",
            "https://api.instagram.com/oauth/access_token",
            data={
                "client_id": self.s.meta_app_id,
                "client_secret": self.s.meta_app_secret,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri,
                "code": code.removesuffix("#_"),
            },
        )
        item = data["data"][0] if isinstance(data.get("data"), list) else data
        return TokenResult(
            access_token=item["access_token"],
            user_id=str(item.get("user_id")),
            permissions=str(item.get("permissions", "")),
        )

    def exchange_long_lived(self, short_token: str) -> TokenResult:
        data = self._request(
            "GET",
            "https://graph.instagram.com/access_token",
            params={
                "grant_type": "ig_exchange_token",
                "client_secret": self.s.meta_app_secret,
                "access_token": short_token,
            },
        )
        return TokenResult(access_token=data["access_token"], expires_in=int(data.get("expires_in", 0)))

    def refresh_token(self, token: str) -> TokenResult:
        data = self._request(
            "GET",
            "https://graph.instagram.com/refresh_access_token",
            params={"grant_type": "ig_refresh_token", "access_token": token},
        )
        return TokenResult(access_token=data["access_token"], expires_in=int(data.get("expires_in", 0)))

    def _auth(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def get_profile(self, token: str) -> Profile:
        data = self._request(
            "GET",
            f"{self.graph}/me",
            params={"fields": "user_id,username,account_type,profile_picture_url"},
            headers=self._auth(token),
        )
        return Profile(
            ig_user_id=str(data.get("user_id") or data["id"]),
            username=data.get("username", ""),
            account_type=data.get("account_type"),
            profile_picture_url=data.get("profile_picture_url"),
        )

    def list_media(self, token: str, ig_user_id: str, limit: int = 25) -> list[MediaItem]:
        data = self._request(
            "GET",
            f"{self.graph}/{ig_user_id}/media",
            params={
                "fields": "id,caption,media_type,media_product_type,permalink,thumbnail_url,media_url,timestamp",
                "limit": limit,
            },
            headers=self._auth(token),
        )
        return [
            MediaItem(
                id=str(m["id"]),
                caption=m.get("caption"),
                media_type=m.get("media_type"),
                media_product_type=m.get("media_product_type"),
                permalink=m.get("permalink"),
                thumbnail_url=m.get("thumbnail_url"),
                media_url=m.get("media_url"),
                timestamp=_parse_ts(m.get("timestamp")),
            )
            for m in data.get("data", [])
        ]

    def subscribe_webhooks(self, token: str, ig_user_id: str) -> bool:
        data = self._request(
            "POST",
            f"{self.graph}/{ig_user_id}/subscribed_apps",
            params={"subscribed_fields": "comments"},
            headers=self._auth(token),
        )
        return bool(data.get("success"))

    def unsubscribe_webhooks(self, token: str, ig_user_id: str) -> bool:
        data = self._request("DELETE", f"{self.graph}/{ig_user_id}/subscribed_apps", headers=self._auth(token))
        return bool(data.get("success"))

    def send_private_reply(self, token: str, ig_user_id: str, comment_id: str, text: str) -> SendResult:
        data = self._request(
            "POST",
            f"{self.graph}/{ig_user_id}/messages",
            json={"recipient": {"comment_id": comment_id}, "message": {"text": text}},
            headers=self._auth(token),
            send=True,
        )
        return SendResult(provider_id=str(data.get("message_id", "")))

    def reply_to_comment(self, token: str, comment_id: str, text: str) -> SendResult:
        data = self._request(
            "POST",
            f"{self.graph}/{comment_id}/replies",
            json={"message": text},
            headers=self._auth(token),
            send=True,
        )
        return SendResult(provider_id=str(data.get("id", "")))


# --------------------------------------------------------------------------- fake


@dataclass
class SentMessage:
    kind: str
    ig_user_id: str | None
    comment_id: str
    text: str


@dataclass
class FakeMetaClient:
    """MOCK adapter. Never contacts Meta. Records calls; supports fault injection for tests."""

    is_mock: bool = True
    sent: list[SentMessage] = field(default_factory=list)
    # queue of errors raised by the next send calls (tests / failure simulation)
    fail_next: list[MetaError] = field(default_factory=list)
    _ids: itertools.count = field(default_factory=lambda: itertools.count(1))
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def authorize_url(self, state: str, redirect_uri: str) -> str:
        # Each mock "consent" yields a distinct fake account.
        code = f"mock-{secrets.token_hex(6)}"
        return f"{redirect_uri}?{urlencode({'code': code, 'state': state})}"

    def exchange_code(self, code: str, redirect_uri: str) -> TokenResult:
        return TokenResult(access_token=f"mock-short-{code}", user_id=None, permissions=get_settings().meta_scopes)

    def exchange_long_lived(self, short_token: str) -> TokenResult:
        return TokenResult(access_token=f"mock-long-{short_token}", expires_in=60 * 24 * 3600)

    def refresh_token(self, token: str) -> TokenResult:
        return TokenResult(access_token=token, expires_in=60 * 24 * 3600)

    def get_profile(self, token: str) -> Profile:
        # Mock profile id derived from token so each mock connection is a distinct "account".
        suffix = str(int(hashlib.sha256(token.encode()).hexdigest(), 16) % 10**9).zfill(9)
        return Profile(ig_user_id=f"mock_1784{suffix}", username=f"demo_creator_{suffix[:4]}",
                       account_type="MEDIA_CREATOR")

    def list_media(self, token: str, ig_user_id: str, limit: int = 25) -> list[MediaItem]:
        now = datetime.now(UTC)
        samples = [
            ("REELS", "Budget outfit haul under ₹999 👗 Comment LINK for the shopping list"),
            ("REELS", "My desk setup tour 💻 comment SETUP and I'll DM you every product"),
            ("FEED", "Skincare routine for oily skin. Comment PRICE for details"),
            ("REELS", "3 gadgets I can't live without ⚡ Comment GADGET"),
            ("FEED", "Weekend trip packing list ✈️"),
            ("REELS", "Free Notion template for students 📚 comment NOTION"),
        ]
        return [
            MediaItem(
                id=f"{ig_user_id}_media_{i + 1}",
                caption=f"[DEMO] {cap}",
                media_type="VIDEO" if kind == "REELS" else "IMAGE",
                media_product_type=kind,
                permalink=None,
                thumbnail_url=None,
                media_url=None,
                timestamp=now - timedelta(days=i * 3 + 1),
            )
            for i, (kind, cap) in enumerate(samples[:limit])
        ]

    def subscribe_webhooks(self, token: str, ig_user_id: str) -> bool:
        return True

    def unsubscribe_webhooks(self, token: str, ig_user_id: str) -> bool:
        return True

    def _send(self, kind: str, ig_user_id: str | None, comment_id: str, text: str) -> SendResult:
        with self._lock:
            if self.fail_next:
                raise self.fail_next.pop(0)
            self.sent.append(SentMessage(kind, ig_user_id, comment_id, text))
            return SendResult(provider_id=f"mock_{kind}_{next(self._ids)}")

    def send_private_reply(self, token: str, ig_user_id: str, comment_id: str, text: str) -> SendResult:
        return self._send("private_reply", ig_user_id, comment_id, text)

    def reply_to_comment(self, token: str, comment_id: str, text: str) -> SendResult:
        return self._send("public_reply", None, comment_id, text)


_client: MetaClient | None = None
_client_lock = threading.Lock()


def get_meta_client() -> MetaClient:
    global _client
    with _client_lock:
        if _client is None:
            _client = LiveMetaClient() if get_settings().meta_mode == "live" else FakeMetaClient()
        return _client


def set_meta_client(client: MetaClient | None) -> None:
    """Override (tests)."""
    global _client
    with _client_lock:
        _client = client
