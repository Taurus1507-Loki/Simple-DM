import base64
import csv
import io
import json
import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select

from app.api.deps import DB, CurrentTenant, OwnerTenant
from app.core.db import utcnow
from app.models import AutomationRule, CommentEvent, Delivery, InstagramAccount, SupportTicket
from app.services import accounts as account_svc
from app.services.audit import audit
from app.services.billing import count_active_rules, count_connected_accounts, current_usage, get_entitlement

router = APIRouter(prefix="/api/v1", tags=["dashboard"])


def usage_out(db: DB, workspace_id: uuid.UUID) -> dict:
    ent = get_entitlement(db, workspace_id)
    u = current_usage(db, workspace_id)
    plan = ent.effective_plan
    return {
        "plan": {"code": plan.code, "name": plan.name},
        "subscription_status": ent.subscription.status,
        "period_start": u.period_start,
        "period_end": u.period_end,
        "dm_limit": u.dm_limit,
        "dm_used": u.used,
        "dm_reserved": u.reserved,
        "dm_blocked": u.blocked,
        "percent": round(100 * (u.used + u.reserved) / u.dm_limit, 1) if u.dm_limit else 100.0,
        "accounts_used": count_connected_accounts(db, workspace_id),
        "accounts_limit": plan.account_limit,
        "active_rules_used": count_active_rules(db, workspace_id),
        "active_rules_limit": plan.active_rule_limit,
        "history_days": plan.history_days,
    }


@router.get("/usage")
def usage(tenant: CurrentTenant, db: DB) -> dict:
    out = usage_out(db, tenant.id)
    db.commit()
    return out


@router.get("/dashboard")
def dashboard(tenant: CurrentTenant, db: DB, days: int = 30) -> dict:
    days = max(1, min(days, 90))
    since = utcnow() - timedelta(days=days)
    ws = tenant.id
    ev = db.execute(
        select(
            func.count(),
            func.sum(case((CommentEvent.state.in_(("matched", "complete", "failed")), 1), else_=0)),
            func.sum(case((CommentEvent.skip_reason == "duplicate_recipient", 1), else_=0)),
            func.sum(case((CommentEvent.skip_reason == "quota_exhausted", 1), else_=0)),
        ).where(CommentEvent.workspace_id == ws, CommentEvent.received_at >= since)
    ).one()
    dl = dict(
        ((a, st), n)
        for a, st, n in db.execute(
            select(Delivery.action, Delivery.state, func.count())
            .where(Delivery.workspace_id == ws, Delivery.created_at >= since)
            .group_by(Delivery.action, Delivery.state)
        )
    )
    dup_webhooks = db.scalar(
        select(func.coalesce(func.sum(InstagramAccount.duplicate_webhooks), 0))
        .where(InstagramAccount.workspace_id == ws)
    ) or 0
    # Daily series (computed in Python for DB portability; bounded by history window).
    series: dict[str, dict[str, int]] = {}
    for i in range(days):
        d = (utcnow() - timedelta(days=days - 1 - i)).date().isoformat()
        series[d] = {"comments": 0, "dms": 0}
    for (ts,) in db.execute(select(CommentEvent.received_at).where(CommentEvent.workspace_id == ws,
                                                                   CommentEvent.received_at >= since)):
        key = ts.date().isoformat()
        if key in series:
            series[key]["comments"] += 1
    for (ts,) in db.execute(select(Delivery.sent_at).where(Delivery.workspace_id == ws,
                                                           Delivery.action == "private_reply",
                                                           Delivery.state == "accepted",
                                                           Delivery.sent_at >= since)):
        key = ts.date().isoformat()
        if key in series:
            series[key]["dms"] += 1
    accounts = db.scalars(select(InstagramAccount).where(InstagramAccount.workspace_id == ws)).all()
    out = {
        "window_days": days,
        "totals": {
            "comments_processed": int(ev[0] or 0),
            "matched": int(ev[1] or 0),
            "dms_sent": dl.get(("private_reply", "accepted"), 0),
            "dms_failed": dl.get(("private_reply", "failed"), 0) + dl.get(("private_reply", "unknown"), 0),
            "replies_sent": dl.get(("public_reply", "accepted"), 0),
            "duplicates_prevented": int(ev[2] or 0) + int(dup_webhooks),
            "quota_blocked": int(ev[3] or 0),
            "pending": dl.get(("private_reply", "pending"), 0) + dl.get(("private_reply", "retry_wait"), 0),
        },
        "active_automations": count_active_rules(db, ws),
        "accounts": [{"id": str(a.id), "username": a.username, "status": a.status, "is_mock": a.is_mock}
                     for a in accounts],
        "usage": usage_out(db, ws),
        "series": [{"date": k, **v} for k, v in series.items()],
        "recent": _activity(db, ws, limit=8)["items"],
    }
    db.commit()
    return out


def _cursor_encode(ts: datetime, eid: uuid.UUID) -> str:
    return base64.urlsafe_b64encode(json.dumps([ts.isoformat(), str(eid)]).encode()).decode()


def _cursor_decode(c: str) -> tuple[datetime, uuid.UUID]:
    try:
        ts, eid = json.loads(base64.urlsafe_b64decode(c.encode()))
        return datetime.fromisoformat(ts), uuid.UUID(eid)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid cursor") from exc


def _activity(db: DB, ws: uuid.UUID, *, limit: int = 25, cursor: str | None = None,
              rule_id: uuid.UUID | None = None, state: str | None = None) -> dict:
    history = get_entitlement(db, ws).effective_plan.history_days
    q = select(CommentEvent).where(CommentEvent.workspace_id == ws,
                                   CommentEvent.received_at >= utcnow() - timedelta(days=history))
    if rule_id:
        q = q.where(CommentEvent.rule_id == rule_id)
    if state:
        q = q.where(CommentEvent.state == state)
    if cursor:  # keyset pagination: stable and index-friendly, unlike OFFSET
        ts, eid = _cursor_decode(cursor)
        q = q.where((CommentEvent.received_at < ts) | ((CommentEvent.received_at == ts) & (CommentEvent.id < eid)))
    events = list(db.scalars(q.order_by(CommentEvent.received_at.desc(), CommentEvent.id.desc()).limit(limit + 1)))
    has_more = len(events) > limit
    events = events[:limit]
    ids = [e.id for e in events]
    deliveries: dict[uuid.UUID, list[Delivery]] = {}
    if ids:
        for d in db.scalars(select(Delivery).where(Delivery.event_id.in_(ids))):
            deliveries.setdefault(d.event_id, []).append(d)
    rules = {r.id: r.name for r in db.scalars(select(AutomationRule).where(AutomationRule.workspace_id == ws))}
    items = []
    for e in events:
        items.append({
            "id": str(e.id),
            "received_at": e.received_at,
            "state": e.state,
            "skip_reason": e.skip_reason,
            "commenter_username": e.commenter_username,
            "text": e.text,
            "rule_id": str(e.rule_id) if e.rule_id else None,
            "rule_name": rules.get(e.rule_id) if e.rule_id else None,
            "simulated": e.is_simulated,
            "deliveries": [
                {"action": d.action, "state": d.state, "attempts": d.attempts, "error_code": d.error_code,
                 "error_message": d.error_message, "sent_at": d.sent_at}
                for d in sorted(deliveries.get(e.id, []), key=lambda d: d.action)
            ],
        })
    next_cursor = _cursor_encode(events[-1].received_at, events[-1].id) if has_more and events else None
    return {"items": items, "next_cursor": next_cursor}


@router.get("/activity")
def activity(tenant: CurrentTenant, db: DB, cursor: str | None = None, limit: int = 25,
             rule_id: uuid.UUID | None = None, state: str | None = None) -> dict:
    return _activity(db, tenant.id, limit=max(1, min(limit, 100)), cursor=cursor, rule_id=rule_id, state=state)


@router.get("/activity/export")
def export_activity(tenant: CurrentTenant, db: DB) -> StreamingResponse:
    plan = get_entitlement(db, tenant.id).effective_plan
    if plan.code in ("free", "starter"):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "CSV export is available on Creator and Agency plans")
    data = _activity(db, tenant.id, limit=5000)["items"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["received_at", "automation", "commenter", "state", "reason", "dm", "public_reply"])
    for it in data:
        acts = {d["action"]: d["state"] for d in it["deliveries"]}
        w.writerow([it["received_at"], it["rule_name"] or "", it["commenter_username"] or "", it["state"],
                    it["skip_reason"] or "", acts.get("private_reply", ""), acts.get("public_reply", "")])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=activity.csv"})


# ---------------------------------------------------------------- workspace + support


class WorkspaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


@router.get("/workspace")
def get_workspace(tenant: CurrentTenant) -> dict:
    ws = tenant.workspace
    return {"id": str(ws.id), "name": ws.name, "role": tenant.role, "onboarding_completed": ws.onboarding_completed}


@router.patch("/workspace")
def rename_workspace(body: WorkspaceIn, tenant: OwnerTenant, db: DB) -> dict:
    tenant.workspace.name = body.name.strip()
    db.commit()
    return get_workspace(tenant)


@router.post("/workspace/onboarding-complete")
def onboarding_complete(tenant: CurrentTenant, db: DB) -> dict:
    tenant.workspace.onboarding_completed = True
    db.commit()
    return {"ok": True}


class DeleteWorkspaceIn(BaseModel):
    confirm_name: str


@router.post("/workspace/delete")
def delete_workspace(body: DeleteWorkspaceIn, tenant: OwnerTenant, db: DB) -> dict:
    if body.confirm_name.strip() != tenant.workspace.name:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Type the workspace name exactly to confirm")
    account_svc.delete_workspace_data(db, tenant.workspace, tenant.user.id)
    db.commit()
    return {"ok": True}


class TicketIn(BaseModel):
    category: str = Field(default="support", pattern="^(support|bug|abuse|billing)$")
    subject: str = Field(min_length=3, max_length=200)
    message: str = Field(min_length=5, max_length=5000)


@router.post("/support", status_code=201)
def create_ticket(body: TicketIn, tenant: CurrentTenant, db: DB) -> dict:
    t = SupportTicket(workspace_id=tenant.id, user_id=tenant.user.id, category=body.category,
                      subject=body.subject, message=body.message)
    db.add(t)
    audit(db, "support.created", workspace_id=tenant.id, actor_user_id=tenant.user.id, target_type="ticket")
    db.commit()
    return {"id": str(t.id), "status": t.status}


@router.get("/support")
def my_tickets(tenant: CurrentTenant, db: DB) -> list[dict]:
    rows = db.scalars(select(SupportTicket).where(SupportTicket.workspace_id == tenant.id)
                      .order_by(SupportTicket.created_at.desc()).limit(50))
    return [{"id": str(t.id), "subject": t.subject, "category": t.category, "status": t.status,
             "created_at": t.created_at} for t in rows]
