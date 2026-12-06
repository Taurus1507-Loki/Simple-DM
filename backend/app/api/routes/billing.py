import json
import secrets
import uuid
from typing import Literal

from dateutil.relativedelta import relativedelta
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import DB, CurrentTenant, OwnerTenant
from app.core.config import get_settings
from app.core.db import utcnow
from app.core.security import hmac_sha256_hex
from app.integrations.payments.provider import MOCK_SUBSCRIPTIONS, get_payment_provider, verify_razorpay_signature
from app.models import Payment, SubscriptionPlan
from app.services.audit import audit
from app.services.billing import get_entitlement
from app.services.payments import handle_billing_event

router = APIRouter(prefix="/api/v1", tags=["billing"])


def plan_out(p: SubscriptionPlan) -> dict:
    return {
        "code": p.code, "name": p.name, "description": p.description,
        "price_monthly_paise": p.price_monthly_paise, "price_yearly_paise": p.price_yearly_paise,
        "currency": p.currency, "dm_limit": p.dm_limit, "account_limit": p.account_limit,
        "active_rule_limit": p.active_rule_limit, "history_days": p.history_days, "features": p.features,
    }


@router.get("/plans")
def list_plans(db: DB) -> list[dict]:
    rows = db.scalars(select(SubscriptionPlan).where(SubscriptionPlan.is_public.is_(True),
                                                     SubscriptionPlan.is_active.is_(True))
                      .order_by(SubscriptionPlan.sort_order))
    return [plan_out(p) for p in rows]


@router.get("/billing")
def billing_overview(tenant: CurrentTenant, db: DB) -> dict:
    ent = get_entitlement(db, tenant.id)
    sub = ent.subscription
    payments = db.scalars(select(Payment).where(Payment.workspace_id == tenant.id)
                          .order_by(Payment.created_at.desc()).limit(50))
    pending = db.get(SubscriptionPlan, sub.pending_plan_id) if sub.pending_plan_id else None
    db.commit()
    return {
        "plan": plan_out(sub.plan),
        "effective_plan": plan_out(ent.effective_plan),
        "status": sub.status,
        "billing_interval": sub.billing_interval,
        "current_period_start": sub.current_period_start,
        "current_period_end": sub.current_period_end,
        "cancel_at_period_end": sub.cancel_at_period_end,
        "pending_plan": pending.code if pending else None,
        "payments_mode": get_settings().payments_mode,
        "payments": [
            {"id": str(p.id), "amount_paise": p.amount_paise, "currency": p.currency, "status": p.status,
             "plan_code": p.plan_code, "invoice_number": p.invoice_number, "paid_at": p.paid_at,
             "failure_reason": p.failure_reason, "created_at": p.created_at}
            for p in payments
        ],
    }


class CheckoutIn(BaseModel):
    plan_code: str
    interval: Literal["monthly", "yearly"] = "monthly"


@router.post("/billing/checkout")
def checkout(body: CheckoutIn, tenant: OwnerTenant, db: DB) -> dict:
    plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == body.plan_code,
                                                    SubscriptionPlan.is_active.is_(True)))
    if plan is None or plan.price_monthly_paise == 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Choose a paid plan")
    if body.interval == "yearly" and not plan.price_yearly_paise:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Annual billing is not available for this plan")
    ent = get_entitlement(db, tenant.id)
    if ent.subscription.plan_id == plan.id and ent.subscription.status == "active" \
            and ent.subscription.billing_interval == body.interval and not ent.subscription.cancel_at_period_end:
        raise HTTPException(status.HTTP_409_CONFLICT, "You are already on this plan")
    provider = get_payment_provider()
    provider_plan_id = plan.razorpay_plan_id_yearly if body.interval == "yearly" else plan.razorpay_plan_id_monthly
    if not provider.is_mock and not provider_plan_id:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "This plan is not yet configured for payments")
    # Price is decided server-side from the provider plan id; the browser never sends an amount.
    session = provider.create_subscription(
        provider_plan_id or f"mock_plan_{plan.code}_{body.interval}", body.interval,
        {"workspace_id": str(tenant.id), "plan_code": plan.code, "interval": body.interval},
    )
    ent.subscription.pending_plan_id = plan.id
    audit(db, "billing.checkout_started", workspace_id=tenant.id, actor_user_id=tenant.user.id,
          target_type="plan", target_id=plan.code, interval=body.interval)
    db.commit()
    return {"checkout_url": session.checkout_url, "subscription_id": session.provider_subscription_id,
            "key_id": session.key_id, "mock": provider.is_mock}


@router.post("/billing/cancel")
def cancel(tenant: OwnerTenant, db: DB) -> dict:
    ent = get_entitlement(db, tenant.id)
    sub = ent.subscription
    if sub.plan.price_monthly_paise == 0 or not sub.provider_subscription_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You are on the free plan")
    get_payment_provider().cancel_subscription(sub.provider_subscription_id, at_cycle_end=True)
    sub.cancel_at_period_end = True
    audit(db, "billing.cancel_requested", workspace_id=tenant.id, actor_user_id=tenant.user.id,
          target_type="subscription", target_id=sub.id)
    db.commit()
    return {"ok": True, "access_until": sub.current_period_end}


@router.get("/billing/invoices/{payment_id}")
def invoice(payment_id: uuid.UUID, tenant: CurrentTenant, db: DB) -> dict:
    p = db.scalar(select(Payment).where(Payment.id == payment_id, Payment.workspace_id == tenant.id))
    if p is None or p.status != "captured":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invoice not found")
    return {
        "invoice_number": p.invoice_number, "issued_at": p.paid_at, "workspace": tenant.workspace.name,
        "billed_to": tenant.user.email, "plan_code": p.plan_code, "amount_paise": p.amount_paise,
        "currency": p.currency, "provider_payment_id": p.provider_payment_id,
        "seller": get_settings().app_name,
        "tax_note": "Tax treatment to be confirmed with a chartered accountant before live billing.",
    }


# --------------------------------------------------------------------------- mock checkout


class MockCompleteIn(BaseModel):
    subscription_id: str
    outcome: Literal["success", "failure"] = "success"


@router.post("/billing/mock/complete")
def mock_complete(body: MockCompleteIn, tenant: OwnerTenant, db: DB) -> dict:
    """MOCK ONLY. Emits a locally *signed* Razorpay-shaped webhook through the real verification path."""
    s = get_settings()
    if s.payments_mode != "mock" or s.is_production:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    mock = MOCK_SUBSCRIPTIONS.get(body.subscription_id)
    if mock is None or mock["notes"].get("workspace_id") != str(tenant.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown checkout")
    plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == mock["notes"]["plan_code"]))
    assert plan is not None
    now = utcnow()
    yearly = mock["interval"] == "yearly"
    end = now + (relativedelta(years=1) if yearly else relativedelta(months=1))
    amount = (plan.price_yearly_paise if yearly else plan.price_monthly_paise) or 0
    pay_id = f"pay_mock_{secrets.token_hex(6)}"
    sub_entity = {"id": body.subscription_id, "status": "active", "notes": mock["notes"],
                  "current_start": int(now.timestamp()), "current_end": int(end.timestamp())}
    pay_entity = {"id": pay_id, "amount": amount, "currency": "INR", "subscription_id": body.subscription_id,
                  "status": "captured" if body.outcome == "success" else "failed",
                  "notes": mock["notes"], "created_at": int(now.timestamp()),
                  "error_description": None if body.outcome == "success" else "Mock card declined"}
    event = "subscription.charged" if body.outcome == "success" else "payment.failed"
    payload = {"event": event, "payload": {"subscription": {"entity": sub_entity}, "payment": {"entity": pay_entity}}}
    raw = json.dumps(payload).encode()
    signature = hmac_sha256_hex(s.razorpay_webhook_secret, raw)
    assert verify_razorpay_signature(raw, signature, s.razorpay_webhook_secret)
    result = handle_billing_event(db, "razorpay", f"evt_mock_{secrets.token_hex(8)}", json.loads(raw))
    db.commit()
    return {"status": result, "event": event}
