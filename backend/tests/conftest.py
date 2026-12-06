import os
import tempfile

# Configure BEFORE importing the app.
_tmp = tempfile.mkdtemp(prefix="commentlink-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["ENVIRONMENT"] = "test"
os.environ["META_MODE"] = "mock"
os.environ["PAYMENTS_MODE"] = "mock"
os.environ["EMAIL_MODE"] = "console"
os.environ["INLINE_WORKER"] = "false"
os.environ["REDIS_URL"] = ""
os.environ["BOOTSTRAP_ADMIN_EMAIL"] = "admin@example.com"
os.environ.setdefault("DISABLE_SQLALCHEMY_CEXT_RUNTIME", "1")

import json  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core import db as dbmod  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.integrations.meta.client import FakeMetaClient, set_meta_client  # noqa: E402
from app.integrations.meta.webhooks import build_comment_payload, sign  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402
from app.services.email import SENT_DEV  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(dbmod.engine)
    Base.metadata.create_all(dbmod.engine)
    yield


@pytest.fixture
def meta() -> FakeMetaClient:
    fake = FakeMetaClient()
    set_meta_client(fake)
    yield fake
    set_meta_client(None)


class ApiClient(TestClient):
    """TestClient that echoes the CSRF cookie into the X-CSRF-Token header (like the frontend)."""

    def request(self, method, url, **kw):  # noqa: ANN001
        headers = dict(kw.pop("headers", None) or {})
        csrf = self.cookies.get("cl_csrf")
        if csrf:
            headers.setdefault("X-CSRF-Token", csrf)
        return super().request(method, url, headers=headers, **kw)


def make_client() -> ApiClient:
    return ApiClient(app)


@pytest.fixture
def client(meta) -> ApiClient:
    with make_client() as c:
        yield c


def register(c: ApiClient, email: str = "creator@example.com", verify: bool = True) -> dict:
    r = c.post("/api/v1/auth/register", json={"email": email, "password": "correct-horse-battery",
                                              "full_name": "Test Creator"})
    assert r.status_code == 201, r.text
    if verify:
        token = r.json()["dev_verification_url"].split("token=")[1]
        assert c.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    return r.json()["user"]


def connect_mock_account(c: ApiClient) -> dict:
    r = c.post("/api/v1/accounts/connect")
    assert r.status_code == 200, r.text
    url = r.json()["authorize_url"]
    path = url.split("testserver" if "testserver" in url else "localhost:3000", 1)[1]
    r = c.get(path, follow_redirects=False)
    assert r.status_code == 302 and "connected=" in r.headers["location"], r.headers.get("location")
    accounts = c.get("/api/v1/accounts").json()
    return accounts[-1]


def create_rule(c: ApiClient, media_id: str, **overrides) -> dict:
    body = {
        "media_id": media_id, "name": "Budget outfit", "trigger_type": "keyword", "match_mode": "whole_word",
        "keywords": ["LINK", "PRICE"], "dm_enabled": True,
        "dm_message": "Thanks for commenting! Here you go", "link_url": "https://example.com/item",
        "link_label": "Product", "reply_enabled": True, "reply_variations": ["Sent! Check your DMs"],
        "activate": True,
    } | overrides
    r = c.post("/api/v1/rules", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def post_comment(c: ApiClient, account_ig_id: str, media_meta_id: str, text: str,
                 commenter: str = "fan_1", comment_id: str | None = None):
    import secrets

    payload = build_comment_payload(account_ig_id, media_meta_id, comment_id or f"c_{secrets.token_hex(6)}",
                                    commenter, f"user_{commenter}", text)
    raw = json.dumps(payload).encode()
    return c.post("/webhooks/meta", content=raw, headers={
        "X-Hub-Signature-256": sign(raw, get_settings().meta_app_secret), "Content-Type": "application/json"})


@pytest.fixture
def setup_rule(client):
    register(client)
    acc = connect_mock_account(client)
    media = client.get(f"/api/v1/accounts/{acc['id']}/media").json()
    rule = create_rule(client, media[0]["id"])
    return {"account": acc, "media": media, "rule": rule}


@pytest.fixture(autouse=True)
def _clear_emails():
    SENT_DEV.clear()
