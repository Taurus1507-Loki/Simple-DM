"""Platform admin API. Hidden (404) for non-admins. All mutations are audited."""

import uuid
from datetime import timedelta

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from app.api.deps import DB, AdminUser
from app.core.db import utcnow
from app.models import (
    AuditLog,
    CommentEvent,
    Delivery,
    InfraExpense,
    InstagramAccount,
    OutboxJob,
    Subscription,
    SubscriptionPlan,
    SupportTicket,
    UsageRecord,
    User,
    Workspace,
    WorkspaceMembership,
)
from app.services.audit import audit
from app.services.billing import enforce_plan_limits
from app.services.platform import get_setting, set_setting

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


def _mrr_paise(db: DB) -> int:
    total = 0
    for sub, plan in db.execute(
        select(Subscription, SubscriptionPlan).join(SubscriptionPlan, SubscriptionPlan.id == Subscription.plan_id)
        .where(Subscription.status.in_(("active", "past_due")), SubscriptionPlan.price_monthly_paise > 0)
    ):
        if sub.billing_interval == "yearly" and plan.price_yearly_paise:
            total += plan.price_yearly_paise // 12
        else:
            total += plan.price_monthly_paise
    return total


@router.get("/overview")
def overview(admin: AdminUser, db: DB) -> dict:
    now = utcnow()
    day = now - timedelta(days=1)
    month = now.strftime("%Y-%m")
    plans = dict(db.execute(
        select(SubscriptionPlan.code, func.count()).join(Subscription, Subscription.plan_id == SubscriptionPlan.id)
        .where(Subscription.status.in_(("active", "past_due"))).group_by(SubscriptionPlan.code)
    ).all())
    oldest_pending = db.scalar(select(func.min(OutboxJob.due_at)).where(OutboxJob.state == "pending",
                                                                        OutboxJob.due_at <= now))
    acc_status = dict(db.execute(select(InstagramAccount.status, func.count())
                                 .group_by(InstagramAccount.status)).all())
    expenses = db.scalar(select(func.coalesce(func.sum(InfraExpense.amount_paise), 0))
                         .where(InfraExpense.month == month)) or 0
    mrr = _mrr_paise(db)
    return {
        "users": db.scalar(select(func.count()).select_from(User)),
        "workspaces": db.scalar(select(func.count()).select_from(Workspace)),
        "suspended_workspaces": db.scalar(select(func.count()).select_from(Workspace)
                                          .where(Workspace.status == "suspended")),
        "subscriptions_by_plan": plans,
        "mrr_paise": mrr,
        "expenses_this_month_paise": int(expenses),
        "margin_this_month_paise": mrr - int(expenses),
        "comments_24h": db.scalar(select(func.count()).select_from(CommentEvent)
                                  .where(CommentEvent.received_at >= day)),
        "dms_24h": db.scalar(select(func.count()).select_from(Delivery).where(
            Delivery.action == "private_reply", Delivery.state == "accepted", Delivery.sent_at >= day)),
        "failed_deliveries_24h": db.scalar(select(func.count()).select_from(Delivery).where(
            Delivery.state.in_(("failed", "unknown")), Delivery.updated_at >= day)),
        "jobs": dict(db.execute(select(OutboxJob.state, func.count()).group_by(OutboxJob.state)).all()),
        "queue_age_seconds": int((now - oldest_pending).total_seconds()) if oldest_pending else 0,
        "instagram_accounts": acc_status,
        "open_tickets": db.scalar(select(func.count()).select_from(SupportTicket)
                                  .where(SupportTicket.status != "resolved")),
        "settings": {"sending_enabled": get_setting(db, "sending_enabled"),
                     "registration_enabled": get_setting(db, "registration_enabled")},
    }


@router.get("/customers")
def customers(admin: AdminUser, db: DB, q: str | None = None, limit: int = 100) -> list[dict]:
    stmt = (
        select(Workspace, User)
        .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
        .join(User, User.id == WorkspaceMembership.user_id)
        .where(WorkspaceMembership.role == "owner")
    )
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(User.email).like(like), func.lower(Workspace.name).like(like)))
    out = []
    for ws, owner in db.execute(stmt.order_by(Workspace.created_at.desc()).limit(min(limit, 500))):
        sub = db.scalar(select(Subscription).where(Subscription.workspace_id == ws.id))
        usage = db.scalar(select(UsageRecord).where(UsageRecord.workspace_id == ws.id)
                          .order_by(UsageRecord.period_start.desc()))
        accounts = db.scalar(select(func.count()).select_from(InstagramAccount).where(
            InstagramAccount.workspace_id == ws.id, InstagramAccount.status != "disconnected"))
        out.append({
            "workspace_id": str(ws.id), "workspace_name": ws.name, "status": ws.status,
            "suspended_reason": ws.suspended_reason, "owner_id": str(owner.id), "owner_email": owner.email,
            "owner_status": owner.status, "email_verified": owner.email_verified_at is not None,
            "plan": sub.plan.code if sub else None, "subscription_status": sub.status if sub else None,
            "accounts": accounts, "dm_used": usage.used if usage else 0, "dm_limit": usage.dm_limit if usage else 0,
            "created_at": ws.created_at,
        })
    return out


class SuspendIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


@router.post("/workspaces/{workspace_id}/suspend")
def suspend_workspace(workspace_id: uuid.UUID, body: SuspendIn, admin: AdminUser, db: DB) -> dict:
    ws = db.get(Workspace, workspace_id)
    if ws is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    ws.status, ws.suspended_reason = "suspended", body.reason
    audit(db, "admin.workspace_suspended", workspace_id=ws.id, actor_user_id=admin.id,
          target_type="workspace", target_id=ws.id, reason=body.reason)
    db.commit()
    return {"ok": True}


@router.post("/workspaces/{workspace_id}/unsuspend")
def unsuspend_workspace(workspace_id: uuid.UUID, admin: AdminUser, db: DB) -> dict:
    ws = db.get(Workspace, workspace_id)
    if ws is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    ws.status, ws.suspended_reason = "active", None
    audit(db, "admin.workspace_unsuspended", workspace_id=ws.id, actor_user_id=admin.id,
          target_type="workspace", target_id=ws.id)
    db.commit()
    return {"ok": True}


@router.post("/users/{user_id}/suspend")
def suspend_user(user_id: uuid.UUID, body: SuspendIn, admin: AdminUser, db: DB) -> dict:
    user = db.get(User, user_id)
    if user is None or user.id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cannot suspend this user")
    user.status = "suspended"
    audit(db, "admin.user_suspended", actor_user_id=admin.id, target_type="user", target_id=user.id,
          reason=body.reason)
    db.commit()
    return {"ok": True}


@router.post("/users/{user_id}/unsuspend")
def unsuspend_user(user_id: uuid.UUID, admin: AdminUser, db: DB) -> dict:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    user.status = "active"
    audit(db, "admin.user_unsuspended", actor_user_id=admin.id, target_type="user", target_id=user.id)
    db.commit()
    return {"ok": True}


@router.get("/instagram-accounts")
def instagram_accounts(admin: AdminUser, db: DB) -> list[dict]:
    rows = db.execute(select(InstagramAccount, Workspace.name)
                      .join(Workspace, Workspace.id == InstagramAccount.workspace_id)
                      .order_by(InstagramAccount.created_at.desc()).limit(500))
    return [{"id": str(a.id), "username": a.username, "workspace": name, "status": a.status,
             "status_reason": a.status_reason, "is_mock": a.is_mock, "webhook_subscribed": a.webhook_subscribed,
             "token_expires_at": a.token_expires_at, "duplicate_webhooks": a.duplicate_webhooks}
            for a, name in rows]


# ----------------------------------------------------------------------------- plans


class PlanIn(BaseModel):
    code: str = Field(pattern="^[a-z0-9_]{2,32}$")
    name: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=255)
    price_monthly_paise: int = Field(ge=0, le=10_000_000)
    price_yearly_paise: int | None = Field(default=None, ge=0, le=100_000_000)
    dm_limit: int = Field(ge=0, le=10_000_000)
    account_limit: int = Field(ge=1, le=1000)
    active_rule_limit: int = Field(ge=0, le=100_000)
    history_days: int = Field(default=30, ge=1, le=3650)
    features: list[str] = Field(default_factory=list, max_length=20)
    is_public: bool = True
    is_active: bool = True
    sort_order: int = 0
    razorpay_plan_id_monthly: str | None = None
    razorpay_plan_id_yearly: str | None = None


def _plan_admin_out(p: SubscriptionPlan) -> dict:
    return {c: getattr(p, c) for c in PlanIn.model_fields} | {"id": str(p.id), "is_default": p.is_default}


@router.get("/plans")
def admin_plans(admin: AdminUser, db: DB) -> list[dict]:
    return [_plan_admin_out(p) for p in db.scalars(select(SubscriptionPlan).order_by(SubscriptionPlan.sort_order))]


@router.post("/plans", status_code=201)
def create_plan(body: PlanIn, admin: AdminUser, db: DB) -> dict:
    if db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == body.code)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Plan code exists")
    p = SubscriptionPlan(**body.model_dump())
    db.add(p)
    audit(db, "admin.plan_created", actor_user_id=admin.id, target_type="plan", target_id=body.code)
    db.commit()
    return _plan_admin_out(p)


@router.put("/plans/{code}")
def update_plan(code: str, body: PlanIn, admin: AdminUser, db: DB) -> dict:
    p = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == code))
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Plan not found")
    before = _plan_admin_out(p)
    for k, v in body.model_dump(exclude={"code"}).items():
        setattr(p, k, v)
    db.flush()
    # Lowered limits apply to existing customers: pause excess rules (never delete).
    paused = 0
    if p.active_rule_limit < before["active_rule_limit"]:
        for (ws_id,) in db.execute(select(Subscription.workspace_id).where(Subscription.plan_id == p.id)):
            paused += enforce_plan_limits(db, ws_id)
    audit(db, "admin.plan_updated", actor_user_id=admin.id, target_type="plan", target_id=code,
          before={k: before[k] for k in ("price_monthly_paise", "dm_limit", "active_rule_limit", "account_limit")},
          rules_paused=paused)
    db.commit()
    return _plan_admin_out(p)


# ----------------------------------------------------------------------------- jobs


@router.get("/jobs")
def jobs(admin: AdminUser, db: DB, state: str = "dead") -> list[dict]:
    rows = db.scalars(select(OutboxJob).where(OutboxJob.state == state)
                      .order_by(OutboxJob.updated_at.desc()).limit(200))
    return [{"id": str(j.id), "kind": j.kind, "state": j.state, "attempts": j.attempts,
             "workspace_id": str(j.workspace_id) if j.workspace_id else None, "last_error": j.last_error,
             "due_at": j.due_at, "updated_at": j.updated_at, "payload": j.payload} for j in rows]


@router.get("/failed-deliveries")
def failed_deliveries(admin: AdminUser, db: DB) -> list[dict]:
    rows = db.scalars(select(Delivery).where(Delivery.state.in_(("failed", "unknown")))
                      .order_by(Delivery.updated_at.desc()).limit(200))
    return [{"id": str(d.id), "workspace_id": str(d.workspace_id), "action": d.action, "state": d.state,
             "attempts": d.attempts, "error_code": d.error_code, "error_message": d.error_message,
             "updated_at": d.updated_at} for d in rows]


@router.post("/jobs/{job_id}/retry")
def retry_job(job_id: uuid.UUID, admin: AdminUser, db: DB) -> dict:
    job = db.get(OutboxJob, job_id)
    if job is None or job.state != "dead":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dead job not found")
    event_id = uuid.UUID(job.payload["event_id"]) if "event_id" in job.payload else None
    if event_id:
        has_deliveries = db.scalar(select(func.count()).select_from(Delivery).where(Delivery.event_id == event_id))
        if has_deliveries:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                "Deliveries already exist for this event; review manually to avoid duplicate DMs")
        ev = db.get(CommentEvent, event_id)
        if ev is not None:
            ev.state, ev.skip_reason, ev.processed_at = "received", None, None
    job.state, job.attempts, job.due_at, job.last_error = "pending", 0, utcnow(), None
    audit(db, "admin.job_retried", actor_user_id=admin.id, target_type="job", target_id=job.id)
    db.commit()
    return {"ok": True}


# ----------------------------------------------------------------------------- support


@router.get("/tickets")
def tickets(admin: AdminUser, db: DB, status_filter: str | None = None) -> list[dict]:
    q = select(SupportTicket, User.email).outerjoin(User, User.id == SupportTicket.user_id)
    if status_filter:
        q = q.where(SupportTicket.status == status_filter)
    return [{"id": str(t.id), "category": t.category, "subject": t.subject, "message": t.message,
             "status": t.status, "admin_notes": t.admin_notes, "user_email": email, "created_at": t.created_at}
            for t, email in db.execute(q.order_by(SupportTicket.created_at.desc()).limit(200))]


class TicketUpdate(BaseModel):
    status: str = Field(pattern="^(open|in_progress|resolved)$")
    admin_notes: str | None = Field(default=None, max_length=5000)


@router.patch("/tickets/{ticket_id}")
def update_ticket(ticket_id: uuid.UUID, body: TicketUpdate, admin: AdminUser, db: DB) -> dict:
    t = db.get(SupportTicket, ticket_id)
    if t is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")
    t.status, t.admin_notes = body.status, body.admin_notes
    audit(db, "admin.ticket_updated", actor_user_id=admin.id, target_type="ticket", target_id=t.id,
          status=body.status)
    db.commit()
    return {"ok": True}


# ----------------------------------------------------------------------------- settings / expenses / audit


class SettingIn(BaseModel):
    enabled: bool


@router.put("/settings/{key}")
def put_setting(key: str, body: SettingIn, admin: AdminUser, db: DB) -> dict:
    if key not in ("sending_enabled", "registration_enabled"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown setting")
    set_setting(db, key, {"enabled": body.enabled})
    audit(db, "admin.setting_changed", actor_user_id=admin.id, target_type="setting", target_id=key,
          enabled=body.enabled)
    db.commit()
    return {"key": key, "enabled": body.enabled}


class ExpenseIn(BaseModel):
    month: str = Field(pattern=r"^\d{4}-\d{2}$")
    category: str = Field(min_length=2, max_length=64)
    amount_paise: int = Field(ge=0, le=100_000_000)
    note: str | None = Field(default=None, max_length=255)


@router.get("/expenses")
def expenses(admin: AdminUser, db: DB) -> list[dict]:
    return [{"id": str(e.id), "month": e.month, "category": e.category, "amount_paise": e.amount_paise,
             "note": e.note} for e in db.scalars(select(InfraExpense).order_by(InfraExpense.month.desc()).limit(200))]


@router.post("/expenses", status_code=201)
def add_expense(body: ExpenseIn, admin: AdminUser, db: DB) -> dict:
    e = InfraExpense(**body.model_dump())
    db.add(e)
    audit(db, "admin.expense_added", actor_user_id=admin.id, target_type="expense", amount=body.amount_paise)
    db.commit()
    return {"id": str(e.id)}


@router.get("/audit")
def audit_log(admin: AdminUser, db: DB, limit: int = 100) -> list[dict]:
    return [{"id": str(a.id), "action": a.action, "workspace_id": str(a.workspace_id) if a.workspace_id else None,
             "actor_user_id": str(a.actor_user_id) if a.actor_user_id else None, "target_type": a.target_type,
             "target_id": a.target_id, "details": a.details, "created_at": a.created_at}
            for a in db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(limit, 500)))]
