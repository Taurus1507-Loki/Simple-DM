"""Plans, subscriptions, entitlements and DM-credit accounting.

Credits: one accepted outgoing action (private reply, or a public-only reply) = 1 credit.
A public reply paired with a successful DM is included. Reservation is an atomic
conditional UPDATE, so concurrent workers can never overspend a period.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from dateutil.relativedelta import relativedelta
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.db import utcnow
from app.models import AutomationRule, InstagramAccount, Subscription, SubscriptionPlan, UsageRecord

# Initial catalogue, seeded once (migration/seed). Afterwards prices are edited by admins in the DB.
DEFAULT_PLANS = [
    dict(code="free", name="Free", description="Try it on one account", price_monthly_paise=0,
         price_yearly_paise=None, dm_limit=300, account_limit=1, active_rule_limit=2, history_days=7,
         is_default=True, sort_order=0,
         features=["Keyword & any-comment triggers", "Custom DM + public reply", "7-day activity history"]),
    dict(code="starter", name="Starter", description="For growing creators", price_monthly_paise=7900,
         price_yearly_paise=79000, dm_limit=3000, account_limit=1, active_rule_limit=15, history_days=30,
         sort_order=1,
         features=["Everything in Free", "15 active automations", "30-day activity history"]),
    dict(code="creator", name="Creator", description="Serious affiliate creators", price_monthly_paise=19900,
         price_yearly_paise=199000, dm_limit=15000, account_limit=2, active_rule_limit=50, history_days=90,
         sort_order=2,
         features=["Everything in Starter", "2 Instagram accounts", "90-day history + CSV export"]),
    dict(code="agency", name="Agency", description="Manage several brands", price_monthly_paise=39900,
         price_yearly_paise=399000, dm_limit=40000, account_limit=5, active_rule_limit=150, history_days=90,
         sort_order=3,
         features=["Everything in Creator", "5 Instagram accounts", "Priority support"]),
]


def seed_plans(db: Session) -> None:
    for p in DEFAULT_PLANS:
        if not db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == p["code"])):
            db.add(SubscriptionPlan(**p))
    db.flush()


def default_plan(db: Session) -> SubscriptionPlan:
    plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.is_default.is_(True)))
    if plan is None:
        seed_plans(db)
        plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.is_default.is_(True)))
    assert plan is not None
    return plan


def period_bounds(anchor: datetime, now: datetime, interval: str = "monthly") -> tuple[datetime, datetime]:
    """Billing period containing `now`, anchored at `anchor` (handles month-length differences)."""
    step = relativedelta(years=1) if interval == "yearly" else relativedelta(months=1)
    # Always offset from the anchor (Jan 31 -> Feb 28 -> Mar 31), never chain from a clamped date.
    n = 0
    while anchor + step * (n + 1) <= now:
        n += 1
    return anchor + step * n, anchor + step * (n + 1)


def create_free_subscription(db: Session, workspace_id: uuid.UUID) -> Subscription:
    plan = default_plan(db)
    now = utcnow()
    sub = Subscription(
        workspace_id=workspace_id, plan_id=plan.id, status="active",
        current_period_start=now, current_period_end=now + relativedelta(months=1),
    )
    db.add(sub)
    db.flush()
    return sub


@dataclass
class Entitlement:
    plan: SubscriptionPlan
    subscription: Subscription
    effective_plan: SubscriptionPlan  # plan whose limits apply right now (free if lapsed)


def get_entitlement(db: Session, workspace_id: uuid.UUID) -> Entitlement:
    sub = db.scalar(select(Subscription).where(Subscription.workspace_id == workspace_id))
    if sub is None:
        sub = create_free_subscription(db, workspace_id)
    now = utcnow()
    # Free plan rolls over automatically; paid plans roll only through verified provider events.
    if sub.plan.price_monthly_paise == 0 and sub.current_period_end <= now and sub.status == "active":
        start, end = period_bounds(sub.current_period_start, now)
        sub.current_period_start, sub.current_period_end = start, end
        db.flush()
    effective = sub.plan
    lapsed = sub.status in ("expired", "canceled") and sub.current_period_end <= now
    grace_over = sub.status == "past_due" and sub.current_period_end + timedelta(days=3) <= now
    if lapsed or grace_over or sub.status == "pending" and sub.plan.price_monthly_paise > 0:
        effective = default_plan(db)
    return Entitlement(plan=sub.plan, subscription=sub, effective_plan=effective)


def current_usage(db: Session, workspace_id: uuid.UUID) -> UsageRecord:
    """Usage row for the current billing period (created on demand, race-safe via unique constraint)."""
    ent = get_entitlement(db, workspace_id)
    sub = ent.subscription
    now = utcnow()
    start, end = sub.current_period_start, sub.current_period_end
    if end <= now:  # paid plan period not yet renewed by provider: count against a rolling period
        start, end = period_bounds(sub.current_period_start, now)
    rec = db.scalar(
        select(UsageRecord).where(UsageRecord.workspace_id == workspace_id, UsageRecord.period_start == start)
    )
    if rec:
        if rec.dm_limit != ent.effective_plan.dm_limit:
            rec.dm_limit = ent.effective_plan.dm_limit  # plan change mid-period applies immediately
            db.flush()
        return rec
    try:
        with db.begin_nested():
            rec = UsageRecord(
                workspace_id=workspace_id, period_start=start, period_end=end,
                dm_limit=ent.effective_plan.dm_limit,
            )
            db.add(rec)
    except IntegrityError:
        rec = db.scalar(
            select(UsageRecord).where(UsageRecord.workspace_id == workspace_id, UsageRecord.period_start == start)
        )
    assert rec is not None
    return rec


def reserve_credit(db: Session, usage_id: uuid.UUID) -> bool:
    """Atomically reserve one credit. Returns False if the period is exhausted."""
    res = db.execute(
        update(UsageRecord)
        .where(UsageRecord.id == usage_id, UsageRecord.used + UsageRecord.reserved < UsageRecord.dm_limit)
        .values(reserved=UsageRecord.reserved + 1)
    )
    return res.rowcount == 1


def commit_credit(db: Session, usage_id: uuid.UUID) -> None:
    db.execute(
        update(UsageRecord)
        .where(UsageRecord.id == usage_id, UsageRecord.reserved > 0)
        .values(reserved=UsageRecord.reserved - 1, used=UsageRecord.used + 1)
    )


def release_credit(db: Session, usage_id: uuid.UUID) -> None:
    db.execute(
        update(UsageRecord)
        .where(UsageRecord.id == usage_id, UsageRecord.reserved > 0)
        .values(reserved=UsageRecord.reserved - 1)
    )


def count_blocked(db: Session, usage_id: uuid.UUID) -> None:
    db.execute(update(UsageRecord).where(UsageRecord.id == usage_id).values(blocked=UsageRecord.blocked + 1))


def count_active_rules(db: Session, workspace_id: uuid.UUID) -> int:
    return db.scalar(
        select(func.count()).select_from(AutomationRule).where(
            AutomationRule.workspace_id == workspace_id, AutomationRule.status == "active"
        )
    ) or 0


def count_connected_accounts(db: Session, workspace_id: uuid.UUID) -> int:
    return db.scalar(
        select(func.count()).select_from(InstagramAccount).where(
            InstagramAccount.workspace_id == workspace_id, InstagramAccount.status != "disconnected"
        )
    ) or 0


def enforce_plan_limits(db: Session, workspace_id: uuid.UUID) -> int:
    """After a downgrade: pause the newest active rules above the cap. Never deletes data."""
    ent = get_entitlement(db, workspace_id)
    limit = ent.effective_plan.active_rule_limit
    active = db.scalars(
        select(AutomationRule)
        .where(AutomationRule.workspace_id == workspace_id, AutomationRule.status == "active")
        .order_by(AutomationRule.activated_at.asc().nulls_first(), AutomationRule.created_at.asc())
    ).all()
    excess = active[limit:]
    for rule in excess:
        rule.status = "paused"
        rule.paused_reason = "plan_limit"
    db.flush()
    return len(excess)
