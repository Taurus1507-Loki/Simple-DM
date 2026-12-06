import uuid
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from app.api.deps import DB, CurrentTenant, CurrentUser, OwnerTenant
from app.core.config import get_settings
from app.core.db import utcnow
from app.integrations.meta.client import MetaError, get_meta_client
from app.models import AutomationRule, InstagramAccount, InstagramMedia
from app.services import accounts as account_svc
from app.services.audit import audit
from app.services.instagram import ConnectError, begin_connect, complete_connect, sync_media

router = APIRouter(prefix="/api/v1/accounts", tags=["instagram"])


def account_out(a: InstagramAccount) -> dict:
    days_left = None
    if a.token_expires_at:
        days_left = max(0, (a.token_expires_at - utcnow()).days)
    health = "healthy"
    if a.status == "reauth_required":
        health = "reconnect_required"
    elif a.status == "disconnected":
        health = "disconnected"
    elif days_left is not None and days_left < 7:
        health = "token_expiring"
    elif not a.webhook_subscribed:
        health = "webhooks_not_subscribed"
    return {
        "id": str(a.id),
        "ig_user_id": a.ig_user_id,
        "username": a.username,
        "profile_picture_url": a.profile_picture_url,
        "account_type": a.account_type,
        "status": a.status,
        "status_reason": a.status_reason,
        "health": health,
        "is_mock": a.is_mock,
        "webhook_subscribed": a.webhook_subscribed,
        "token_expires_in_days": days_left,
        "connected_at": a.connected_at,
    }


def _get_account(db: DB, tenant_id: uuid.UUID, account_id: uuid.UUID) -> InstagramAccount:
    acc = db.scalar(select(InstagramAccount).where(InstagramAccount.id == account_id,
                                                   InstagramAccount.workspace_id == tenant_id))
    if acc is None:  # 404 (not 403) for other tenants' ids: no existence oracle
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found")
    return acc


@router.get("")
def list_accounts(tenant: CurrentTenant, db: DB) -> list[dict]:
    rows = db.scalars(select(InstagramAccount).where(InstagramAccount.workspace_id == tenant.id)
                      .order_by(InstagramAccount.created_at))
    return [account_out(a) for a in rows]


@router.post("/connect")
def connect(tenant: OwnerTenant, db: DB) -> dict:
    if tenant.user.email_verified_at is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Verify your email before connecting Instagram")
    meta = get_meta_client()
    try:
        url = begin_connect(db, meta, tenant.user.id, tenant.id)
    except ConnectError as err:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, str(err)) from err
    db.commit()
    return {"authorize_url": url, "mock": meta.is_mock}


@router.get("/oauth/callback", include_in_schema=False)
def oauth_callback(
    user: CurrentUser,
    db: DB,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    error_description: str | None = None,
) -> RedirectResponse:
    app_url = get_settings().public_app_url
    if error or not code or not state:
        reason = "denied" if error else "missing_code"
        return RedirectResponse(f"{app_url}/app/accounts?{urlencode({'error': reason})}", status_code=302)
    try:
        acc = complete_connect(db, get_meta_client(), user.id, code, state)
        db.commit()
    except ConnectError as err:
        db.rollback()  # the state's one-time consumption was already committed
        q =urlencode({"error": err.code, "message": str(err)})
        return RedirectResponse(f"{app_url}/app/accounts?{q}", status_code=302)
    return RedirectResponse(f"{app_url}/app/accounts?{urlencode({'connected': acc.username})}", status_code=302)


@router.get("/{account_id}/media")
def list_media(account_id: uuid.UUID, tenant: CurrentTenant, db: DB) -> list[dict]:
    acc = _get_account(db, tenant.id, account_id)
    media = db.scalars(select(InstagramMedia).where(InstagramMedia.ig_account_id == acc.id,
                                                    InstagramMedia.workspace_id == tenant.id)
                       .order_by(InstagramMedia.posted_at.desc().nulls_last()))
    rules = {
        r.media_id: r
        for r in db.scalars(select(AutomationRule).where(AutomationRule.ig_account_id == acc.id,
                                                         AutomationRule.status != "archived"))
    }
    out = []
    for m in media:
        r = rules.get(m.id)
        out.append({
            "id": str(m.id), "meta_media_id": m.meta_media_id, "caption": m.caption,
            "media_type": m.media_type, "media_product_type": m.media_product_type,
            "permalink": m.permalink, "thumbnail_url": m.thumbnail_url or (
                m.media_url if m.media_type == "IMAGE" else None),
            "posted_at": m.posted_at,
            "rule": {"id": str(r.id), "name": r.name, "status": r.status} if r else None,
        })
    return out


@router.post("/{account_id}/sync-media")
def refresh_media(account_id: uuid.UUID, tenant: CurrentTenant, db: DB) -> dict:
    acc = _get_account(db, tenant.id, account_id)
    if acc.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Reconnect this Instagram account first")
    try:
        n = sync_media(db, get_meta_client(), acc)
    except MetaError as err:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Instagram error: {err}") from err
    db.commit()
    return {"synced": n}


@router.post("/{account_id}/disconnect")
def disconnect(account_id: uuid.UUID, tenant: OwnerTenant, db: DB) -> dict:
    acc = _get_account(db, tenant.id, account_id)
    account_svc.disconnect_instagram(db, acc, tenant.user.id)
    db.commit()
    return account_out(acc)


@router.delete("/{account_id}")
def remove(account_id: uuid.UUID, tenant: OwnerTenant, db: DB) -> dict:
    """Permanently remove a disconnected account and its rules/history from this workspace."""
    acc = _get_account(db, tenant.id, account_id)
    if acc.status != "disconnected":
        account_svc.disconnect_instagram(db, acc, tenant.user.id)
    audit(db, "instagram.removed", workspace_id=tenant.id, actor_user_id=tenant.user.id,
          target_type="instagram_account", target_id=acc.id)
    db.delete(acc)
    db.commit()
    return {"ok": True}
