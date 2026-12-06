"""Auth, CSRF, tenant isolation (IDOR), webhook signatures, OAuth state, token secrecy."""

import json

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.integrations.meta.webhooks import build_comment_payload, parse_comment_changes, sign, verify_signature
from app.models import InstagramAccount
from tests.conftest import connect_mock_account, create_rule, make_client, post_comment, register


def test_signature_verification_unit():
    body = b'{"object":"instagram"}'
    good = sign(body, "secret")
    assert verify_signature(body, good, "secret")
    assert not verify_signature(body, good, "other")
    assert not verify_signature(body + b" ", good, "secret")
    assert not verify_signature(body, None, "secret")
    assert not verify_signature(body, "sha1=abc", "secret")


def test_parse_ignores_other_fields():
    p = build_comment_payload("acc", "m", "c", "u", "name", "hi")
    p["entry"][0]["changes"].append({"field": "mentions", "value": {}})
    parsed = parse_comment_changes(p)
    assert len(parsed) == 1 and parsed[0].commenter_id == "u"
    assert parse_comment_changes({"object": "page"}) == []


def test_webhook_verification_handshake(client):
    s = get_settings()
    ok = client.get("/webhooks/meta", params={"hub.mode": "subscribe", "hub.verify_token": s.meta_verify_token,
                                              "hub.challenge": "12345"})
    assert ok.status_code == 200 and ok.text == "12345"
    bad = client.get("/webhooks/meta", params={"hub.mode": "subscribe", "hub.verify_token": "nope",
                                               "hub.challenge": "1"})
    assert bad.status_code == 403


def test_forged_webhook_rejected(client, setup_rule):
    acc, media = setup_rule["account"], setup_rule["media"][0]
    raw = json.dumps(build_comment_payload(acc["ig_user_id"], media["meta_media_id"], "c1", "u", "u", "link")).encode()
    r = client.post("/webhooks/meta", content=raw, headers={"X-Hub-Signature-256": sign(raw, "wrong-secret")})
    assert r.status_code == 401
    r = client.post("/webhooks/meta", content=raw)
    assert r.status_code == 401


def test_csrf_required_for_state_changes(client):
    register(client)
    r = client.post("/api/v1/accounts/connect", headers={"X-CSRF-Token": "forged"})
    assert r.status_code == 403
    # raw TestClient request without header
    from fastapi.testclient import TestClient

    r = TestClient.request(client, "POST", "/api/v1/accounts/connect")
    assert r.status_code == 403


def test_login_errors_are_generic(client):
    register(client)
    client.post("/api/v1/auth/logout")
    a = client.post("/api/v1/auth/login", json={"email": "creator@example.com", "password": "wrong-password!"})
    b = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "wrong-password!"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()
    ok = client.post("/api/v1/auth/login", json={"email": "creator@example.com", "password": "correct-horse-battery"})
    assert ok.status_code == 200


def test_unverified_user_cannot_connect_instagram(client):
    register(client, verify=False)
    assert client.post("/api/v1/accounts/connect").status_code == 403


def test_password_reset_revokes_sessions(client):
    register(client)
    r = client.post("/api/v1/auth/forgot-password", json={"email": "creator@example.com"})
    token = r.json()["dev_reset_url"].split("token=")[1]
    r = client.post("/api/v1/auth/reset-password", json={"token": token, "password": "a-new-long-password"})
    assert r.is_success
    assert client.get("/api/v1/auth/me").status_code == 401  # old session revoked
    # token is single-use
    assert client.post("/api/v1/auth/reset-password",
                       json={"token": token, "password": "another-password1"}).status_code == 400


def test_cross_tenant_access_is_denied(client, meta):
    register(client, "alice@example.com")
    acc_a = connect_mock_account(client)
    media_a = client.get(f"/api/v1/accounts/{acc_a['id']}/media").json()
    rule_a = create_rule(client, media_a[0]["id"])

    with make_client() as bob:
        register(bob, "bob@example.com")
        assert bob.get(f"/api/v1/rules/{rule_a['id']}").status_code == 404
        assert bob.patch(f"/api/v1/rules/{rule_a['id']}", json={"name": "x", "trigger_type": "any",
                                                              "dm_message": "hi"}).status_code == 404
        assert bob.post(f"/api/v1/rules/{rule_a['id']}/pause").status_code == 404
        assert bob.delete(f"/api/v1/rules/{rule_a['id']}").status_code == 404
        assert bob.get(f"/api/v1/accounts/{acc_a['id']}/media").status_code == 404
        assert bob.post(f"/api/v1/accounts/{acc_a['id']}/disconnect").status_code == 404
        r = bob.post("/api/v1/rules", json={"media_id": media_a[1]["id"], "name": "steal", "trigger_type": "any",
                                            "dm_message": "hi"})
        assert r.status_code == 404
        assert bob.get("/api/v1/rules").json() == []
        assert bob.get("/api/v1/activity").json()["items"] == []
        # Forged workspace header pointing at Alice's workspace
        ws_a = client.get("/api/v1/workspace").json()["id"]
        assert bob.get("/api/v1/rules", headers={"X-Workspace-Id": ws_a}).status_code == 404
        # Simulator cannot target another tenant's media
        assert bob.post("/api/v1/dev/simulate-comment",
                        json={"media_id": media_a[0]["id"], "text": "link"}).status_code == 404
        # Admin API is invisible to customers
        assert bob.get("/api/v1/admin/overview").status_code == 404


def test_instagram_account_cannot_join_two_workspaces(client, meta):
    register(client, "alice@example.com")
    connect_mock_account(client)
    with SessionLocal() as db:
        ig_id = db.scalar(select(InstagramAccount.ig_user_id))
    # Force Bob's mock profile to resolve to the same Instagram account id
    original = meta.get_profile

    def same_profile(token):
        p = original(token)
        p.ig_user_id = ig_id
        return p

    meta.get_profile = same_profile
    with make_client() as bob:
        register(bob, "bob@example.com")
        url = bob.post("/api/v1/accounts/connect").json()["authorize_url"]
        r = bob.get(url.split("localhost:3000", 1)[1], follow_redirects=False)
        assert "error=already_connected" in r.headers["location"]


def test_oauth_state_is_single_use_and_user_bound(client, meta):
    register(client, "alice@example.com")
    url = client.post("/api/v1/accounts/connect").json()["authorize_url"]
    path = url.split("localhost:3000", 1)[1]
    with make_client() as bob:
        register(bob, "bob@example.com")
        r = bob.get(path, follow_redirects=False)  # Bob replays Alice's callback
        assert "error=invalid_state" in r.headers["location"]
    r = client.get(path, follow_redirects=False)  # Bob's attempt did not burn Alice's state
    assert "connected=" in r.headers["location"]
    r = client.get(path, follow_redirects=False)  # but it is single-use
    assert "error=invalid_state" in r.headers["location"]


def test_tokens_never_exposed_or_logged(client, meta, setup_rule, capsys):
    accounts = client.get("/api/v1/accounts").json()
    assert all("token" not in k or k == "token_expires_in_days" for a in accounts for k in a)
    with SessionLocal() as db:
        acc = db.scalar(select(InstagramAccount))
        assert acc.encrypted_token and "mock-long" not in acc.encrypted_token  # encrypted at rest
    post_comment(client, setup_rule["account"]["ig_user_id"], setup_rule["media"][0]["meta_media_id"], "link")
    from app.workers.jobs import drain

    drain()
    out = capsys.readouterr().out
    assert "mock-long-" not in out


def test_redaction():
    from app.core.logging import redact

    assert redact({"access_token": "abc", "nested": {"password": "x"}}) == {
        "access_token": "[REDACTED]", "nested": {"password": "[REDACTED]"}}
    assert "[REDACTED]" in redact("GET /x?access_token=EAAB123 Bearer zzz")


def test_account_deletion_removes_tenant_data(client, meta, setup_rule):
    r = client.post("/api/v1/auth/delete-account", json={"password": "correct-horse-battery", "confirm": "DELETE"})
    assert r.status_code == 200 and r.json()["confirmation_code"]
    with SessionLocal() as db:
        assert db.scalar(select(InstagramAccount)) is None
    assert client.get("/api/v1/auth/me").status_code == 401


def test_meta_data_deletion_callback(client, meta, setup_rule):
    import base64
    import hashlib
    import hmac

    secret = get_settings().meta_app_secret
    payload = base64.urlsafe_b64encode(json.dumps({"user_id": setup_rule["account"]["ig_user_id"],
                                                   "algorithm": "HMAC-SHA256"}).encode()).decode().rstrip("=")
    sig = base64.urlsafe_b64encode(hmac.new(secret.encode(), payload.encode(), hashlib.sha256).digest()).decode()
    r = client.post("/webhooks/meta/data-deletion", data={"signed_request": f"{sig.rstrip('=')}.{payload}"})
    assert r.status_code == 200
    code = r.json()["confirmation_code"]
    assert client.get(f"/api/v1/data-deletion/{code}").json()["status"] == "completed"
    assert client.get("/api/v1/accounts").json() == []
    bad = client.post("/webhooks/meta/data-deletion", data={"signed_request": f"AAAA.{payload}"})
    assert bad.status_code == 400
