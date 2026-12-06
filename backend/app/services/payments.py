"""Subscription state machine driven ONLY by verified payment webhooks.

The browser redirect after checkout never activates anything. Events are deduplicated
by provider event id; periods only move forward, so out-of-order delivery is harmless.
"""

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.db import utcnow
from app.core.logging import log
from app.integrations.payments.provider import get_payment_provider
from app.models import BillingEvent, Payment, Subscription, SubscriptionPlan
from app.services.audit import audit
from app.services.billing import enforce_plan_limits, get_entitlement

logger = logging.getLogger(__name__)

ACTIVATING = {"subscription.activated", "subscription.charged", "subscription.resumed"}
PAST_DUE = {"subscription.pending", "subscription.halted"}
ENDED = {"subscription.cancelled", "subscription.completed", "subscription.expired"}


def _ts(v: object) -> datetime | None:
    return datetime.fromtimestamp(int(v), UTC) if isinstance(v, int | float) and v else None


def _invoice_number(payment_id: str) -> str:
    return f"CL-{utcnow():%Y%m}-{payment_id[-8:].upper()}"


def handle_billing_event(db: Session, provider: str, event_id: str, payload: dict) -> str:
    event_type = str(payload.get("event", ""))
    try:
        with db.begin_nested():
            row = BillingEvent(provider=provider, event_id=event_id[:128], event_type=event_type, payload=payload)
            db.add(row)
            db.flush()
    except IntegrityError:
        return "duplicate"

    body = payload.get("payload") or {}
    sub_entity = (body.get("subscription") or {}).get("entity") or {}
    pay_entity = (body.get("payment") or {}).get("entity") or {}
    sub_id = sub_entity.get("id") or pay_entity.get("subscription_id")

    # Prefer authoritative state from the provider (handles out-of-order events) when available.
    if sub_id:
        remote = get_payment_provider().fetch_subscription(sub_id)
        if remote:
            sub_entity = {**sub_entity, **remote}

    notes = sub_entity.get("notes") or {}
    workspace_id = notes.get("workspace_id")
    sub = None
    if sub_id:
        sub = db.scalar(select(Subscription).where(Subscription.provider_subscription_id == sub_id))
    if sub is None and workspace_id:
        try:
            sub = db.scalar(select(Subscription).where(Subscription.workspace_id == uuid.UUID(str(workspace_id))))
        except ValueError:
            sub = None
    if sub is None:
        row.error = "subscription not found"
        row.processed_at = utcnow()
        log(logger, logging.WARNING, "billing event for unknown subscription", event_type=event_type)
        return "ignored"

    plan = None
    if notes.get("plan_code"):
        plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == notes["plan_code"]))

    if pay_entity.get("id"):
        _record_payment(db, sub, pay_entity, plan, event_type)

    is_current = sub.provider_subscription_id == sub_id
    if event_type in ACTIVATING and plan is not None:
        old_provider_sub = sub.provider_subscription_id
        if not is_current and old_provider_sub:
            # Upgrade/downgrade: the new provider subscription replaces the old one.
            try:
                get_payment_provider().cancel_subscription(old_provider_sub, at_cycle_end=False)
            except Exception:  # noqa: BLE001 - surfaced in logs/admin; must not block activation
                logger.exception("failed to cancel previous provider subscription")
        start = _ts(sub_entity.get("current_start")) or utcnow()
        end = _ts(sub_entity.get("current_end"))
        previous_plan = sub.plan
        sub.plan_id = plan.id
        sub.provider = provider
        sub.provider_subscription_id = sub_id
        sub.billing_interval = notes.get("interval", "monthly")
        sub.status = "active"
        sub.pending_plan_id = None
        sub.cancel_at_period_end = False
        sub.canceled_at = None
        if end and (not is_current or end >= sub.current_period_end):  # only move forward
            sub.current_period_start, sub.current_period_end = start, end
        db.flush()
        db.expire(sub, ["plan"])
        if previous_plan.dm_limit > plan.dm_limit or previous_plan.active_rule_limit > plan.active_rule_limit:
            enforce_plan_limits(db, sub.workspace_id)
        audit(db, "billing.subscription_active", workspace_id=sub.workspace_id, target_type="subscription",
              target_id=sub.id, plan=plan.code, event=event_type)
    elif is_current and event_type in PAST_DUE:
        sub.status = "past_due"
        audit(db, "billing.past_due", workspace_id=sub.workspace_id, target_type="subscription", target_id=sub.id)
    elif is_current and event_type in ENDED:
        sub.status = "canceled"
        sub.canceled_at = utcnow()
        end = _ts(sub_entity.get("current_end") or sub_entity.get("ended_at"))
        if end:
            sub.current_period_end = end
        audit(db, "billing.canceled", workspace_id=sub.workspace_id, target_type="subscription", target_id=sub.id)
    elif event_type == "payment.failed" and is_current:
        sub.status = "past_due"

    row.processed_at = utcnow()
    db.flush()
    if sub.status in ("canceled", "expired"):
        get_entitlement(db, sub.workspace_id)
    return "processed"


def _record_payment(db: Session, sub: Subscription, p: dict, plan: SubscriptionPlan | None, event_type: str) -> None:
    pid = str(p["id"])
    existing = db.scalar(select(Payment).where(Payment.provider_payment_id == pid))
    status = "captured" if p.get("status") in ("captured", "authorized") and event_type != "payment.failed" \
        else "failed" if p.get("status") == "failed" or event_type == "payment.failed" else str(p.get("status"))
    if existing:
        existing.status = status
        return
    amount = int(p.get("amount") or 0)
    if plan and status == "captured":
        expected = plan.price_yearly_paise if (p.get("notes") or {}).get("interval") == "yearly" \
            else plan.price_monthly_paise
        if expected and amount and amount != expected:
            log(logger, logging.WARNING, "payment amount differs from catalogue", plan=plan.code,
                amount=amount, expected=expected)
    db.add(Payment(
        workspace_id=sub.workspace_id, subscription_id=sub.id, plan_code=plan.code if plan else None,
        provider="razorpay", provider_payment_id=pid, amount_paise=amount,
        currency=str(p.get("currency") or "INR"), status=status,
        invoice_number=_invoice_number(pid) if status == "captured" else None,
        failure_reason=(p.get("error_description") or None) if status == "failed" else None,
        paid_at=_ts(p.get("created_at")) or utcnow() if status == "captured" else None,
    ))
