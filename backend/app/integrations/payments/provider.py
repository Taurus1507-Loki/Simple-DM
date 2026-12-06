"""Payment provider adapters: Razorpay Subscriptions (live) and a clearly-labelled mock.

Razorpay API (verify against https://razorpay.com/docs/api/payments/subscriptions/ before go-live):
- POST /v1/subscriptions                {plan_id, total_count, customer_notify, notes}
- POST /v1/subscriptions/{id}/cancel    {cancel_at_cycle_end: 0|1}
- GET  /v1/subscriptions/{id}
- Webhook header X-Razorpay-Signature = hex HMAC-SHA256(raw body, webhook secret)
"""

import secrets
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.core.config import get_settings
from app.core.security import constant_time_equals, hmac_sha256_hex


def verify_razorpay_signature(raw: bytes, header: str | None, secret: str) -> bool:
    if not header:
        return False
    return constant_time_equals(hmac_sha256_hex(secret, raw), header)


@dataclass
class CheckoutSession:
    provider_subscription_id: str
    checkout_url: str | None  # hosted page (Razorpay short_url) or mock page
    key_id: str | None = None  # for Razorpay Checkout JS


class PaymentProvider(Protocol):
    name: str
    is_mock: bool

    def create_subscription(self, provider_plan_id: str, interval: str, notes: dict) -> CheckoutSession: ...
    def cancel_subscription(self, provider_subscription_id: str, at_cycle_end: bool) -> None: ...
    def fetch_subscription(self, provider_subscription_id: str) -> dict | None: ...


class RazorpayProvider:
    name = "razorpay"
    is_mock = False

    def __init__(self) -> None:
        s = get_settings()
        self.key_id = s.razorpay_key_id
        self.http = httpx.Client(base_url="https://api.razorpay.com/v1", auth=(s.razorpay_key_id,
                                 s.razorpay_key_secret), timeout=20)

    def create_subscription(self, provider_plan_id: str, interval: str, notes: dict) -> CheckoutSession:
        resp = self.http.post("/subscriptions", json={
            "plan_id": provider_plan_id,
            "total_count": 10 if interval == "yearly" else 120,
            "customer_notify": 1,
            "notes": notes,
        })
        resp.raise_for_status()
        data = resp.json()
        return CheckoutSession(provider_subscription_id=data["id"], checkout_url=data.get("short_url"),
                               key_id=self.key_id)

    def cancel_subscription(self, provider_subscription_id: str, at_cycle_end: bool) -> None:
        resp = self.http.post(f"/subscriptions/{provider_subscription_id}/cancel",
                              json={"cancel_at_cycle_end": 1 if at_cycle_end else 0})
        resp.raise_for_status()

    def fetch_subscription(self, provider_subscription_id: str) -> dict | None:
        resp = self.http.get(f"/subscriptions/{provider_subscription_id}")
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()


class MockPaymentProvider:
    """MOCK: no money moves. The mock checkout page triggers a locally signed webhook."""

    name = "razorpay"  # emits Razorpay-shaped events so the same webhook code path is exercised
    is_mock = True

    def create_subscription(self, provider_plan_id: str, interval: str, notes: dict) -> CheckoutSession:
        sub_id = f"sub_mock_{secrets.token_hex(6)}"
        url = f"{get_settings().public_app_url}/app/billing/mock-checkout?subscription_id={sub_id}"
        MOCK_SUBSCRIPTIONS[sub_id] = {"id": sub_id, "plan_id": provider_plan_id, "notes": notes,
                                      "interval": interval, "status": "created"}
        return CheckoutSession(provider_subscription_id=sub_id, checkout_url=url)

    def cancel_subscription(self, provider_subscription_id: str, at_cycle_end: bool) -> None:
        if provider_subscription_id in MOCK_SUBSCRIPTIONS:
            MOCK_SUBSCRIPTIONS[provider_subscription_id]["status"] = "cancelled"

    def fetch_subscription(self, provider_subscription_id: str) -> dict | None:
        return None  # mock has no authoritative remote state; webhook payload is used


MOCK_SUBSCRIPTIONS: dict[str, dict] = {}
_provider: PaymentProvider | None = None


def get_payment_provider() -> PaymentProvider:
    global _provider
    if _provider is None:
        _provider = RazorpayProvider() if get_settings().payments_mode == "razorpay" else MockPaymentProvider()
    return _provider
