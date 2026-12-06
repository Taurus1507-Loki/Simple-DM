"""Plans, checkout, verified webhooks, enforcement and admin controls."""

import json
from datetime import UTC, datetime

from app.core.config import get_settings
from app.core.security import hmac_sha256_hex
from app.services.billing import period_bounds
from tests.conftest import connect_mock_account, create_rule, make_client, register


def test_public_plans_come_from_database(client):
    plans = client.get("/api/v1/plans").json()
    assert [p["code"] for p in plans] == ["free", "starter", "creator", "agency"]
    assert plans[1]["price_monthly_paise"] == 7900


def test_period_bounds_handles_month_ends():
    anchor = datetime(2026, 1, 31, tzinfo=UTC)
    start, end = period_bounds(anchor, datetime(2026, 3, 15, tzinfo=UTC))
    assert start == datetime(2026, 2, 28, tzinfo=UTC) and end == datetime(2026, 3, 31, tzinfo=UTC)


def test_free_plan_limits_enforced(client, setup_rule):
    media = setup_rule["media"]
    create_rule(client, media[1]["id"], name="second")
    r = client.post("/api/v1/rules", json={"media_id": media[2]["id"], "name": "third", "trigger_type": "any",
                                           "dm_message": "hi", "activate": True})
    assert r.status_code == 402
    # second Instagram account blocked on free plan
    assert client.post("/api/v1/accounts/connect").status_code == 402


def test_one_active_rule_per_post(client, setup_rule):
    media = setup_rule["media"][0]
    r = client.post("/api/v1/rules", json={"media_id": media["id"], "name": "dup", "trigger_type": "any",
                                           "dm_message": "hi", "activate": True})
    assert r.status_code == 409


def test_checkout_activates_only_after_verified_webhook(client, meta):
    register(client)
    r = client.post("/api/v1/billing/checkout", json={"plan_code": "creator", "interval": "monthly"})
    assert r.status_code == 200 and r.json()["mock"] is True
    sub_id = r.json()["subscription_id"]
    # Redirect/return alone does not upgrade.
    assert client.get("/api/v1/billing").json()["plan"]["code"] == "free"
    # Failed payment keeps free plan.
    assert client.post("/api/v1/billing/mock/complete",
                       json={"subscription_id": sub_id, "outcome": "failure"}).json()["status"] == "processed"
    assert client.get("/api/v1/billing").json()["plan"]["code"] == "free"
    ok = client.post("/api/v1/billing/mock/complete", json={"subscription_id": sub_id, "outcome": "success"})
    assert ok.json()["status"] == "processed"
    b = client.get("/api/v1/billing").json()
    assert b["plan"]["code"] == "creator" and b["status"] == "active"
    captured = [p for p in b["payments"] if p["status"] == "captured"]
    assert captured and captured[0]["amount_paise"] == 19900 and captured[0]["invoice_number"]
    assert client.get("/api/v1/usage").json()["dm_limit"] == 15000
    inv = client.get(f"/api/v1/billing/invoices/{captured[0]['id']}")
    assert inv.status_code == 200


def test_razorpay_webhook_signature_and_dedupe(client):
    register(client)
    ws = client.get("/api/v1/workspace").json()["id"]
    payload = {"event": "subscription.activated", "payload": {"subscription": {"entity": {
        "id": "sub_test_1", "notes": {"workspace_id": ws, "plan_code": "starter", "interval": "monthly"},
        "current_start": 1_800_000_000, "current_end": 1_802_592_000}}}}
    raw = json.dumps(payload).encode()
    assert client.post("/webhooks/razorpay", content=raw,
                       headers={"X-Razorpay-Signature": "bad"}).status_code == 401
    sig = hmac_sha256_hex(get_settings().razorpay_webhook_secret, raw)
    h = {"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": "evt_1"}
    assert client.post("/webhooks/razorpay", content=raw, headers=h).json()["status"] == "processed"
    assert client.post("/webhooks/razorpay", content=raw, headers=h).json()["status"] == "duplicate"
    assert client.get("/api/v1/billing").json()["plan"]["code"] == "starter"
    # cancellation keeps access until period end
    cancel = {"event": "subscription.cancelled", "payload": {"subscription": {"entity": {
        "id": "sub_test_1", "notes": {"workspace_id": ws}, "current_end": 1_802_592_000}}}}
    raw2 = json.dumps(cancel).encode()
    client.post("/webhooks/razorpay", content=raw2, headers={
        "X-Razorpay-Signature": hmac_sha256_hex(get_settings().razorpay_webhook_secret, raw2),
        "X-Razorpay-Event-Id": "evt_2"})
    b = client.get("/api/v1/billing").json()
    assert b["status"] == "canceled" and b["effective_plan"]["code"] == "starter"  # paid until period end


def test_admin_price_change_and_downgrade_pauses_rules(client, meta):
    with make_client() as admin:
        register(admin, "admin@example.com")
        assert admin.get("/api/v1/admin/overview").status_code == 200
        register(client)
        acc = connect_mock_account(client)
        media = client.get(f"/api/v1/accounts/{acc['id']}/media").json()
        create_rule(client, media[0]["id"], name="r1")
        create_rule(client, media[1]["id"], name="r2")
        plan = next(p for p in admin.get("/api/v1/admin/plans").json() if p["code"] == "free")
        plan.update(active_rule_limit=1, price_monthly_paise=0)
        body = {k: v for k, v in plan.items() if k not in ("id", "is_default")}
        assert admin.put("/api/v1/admin/plans/free", json=body).status_code == 200
        rules = client.get("/api/v1/rules").json()
        assert sorted(r["status"] for r in rules) == ["active", "paused"]
        paused = next(r for r in rules if r["status"] == "paused")
        assert paused["paused_reason"] == "plan_limit"
        # Admin can suspend a customer workspace
        ws = client.get("/api/v1/workspace").json()["id"]
        assert admin.post(f"/api/v1/admin/workspaces/{ws}/suspend", json={"reason": "spam reports"}).is_success
        assert client.get("/api/v1/rules").status_code == 403
