"""Instagram account connection (OAuth) and media sync."""

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import utcnow
from app.core.security import decrypt_secret, encrypt_secret, hash_token, new_token
from app.integrations.meta.client import MetaClient, MetaError
from app.models import InstagramAccount, InstagramMedia, OAuthState
from app.services.audit import audit
from app.services.billing import count_connected_accounts, get_entitlement


class ConnectError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def redirect_uri() -> str:
    # Browser reaches the API through the frontend origin (Next.js rewrite), so session cookies apply.
    return f"{get_settings().public_app_url}/api/v1/accounts/oauth/callback"


def check_account_limit(db: Session, workspace_id: uuid.UUID) -> None:
    ent = get_entitlement(db, workspace_id)
    if count_connected_accounts(db, workspace_id) >= ent.effective_plan.account_limit:
        raise ConnectError(
            "account_limit",
            f"Your {ent.effective_plan.name} plan allows {ent.effective_plan.account_limit} Instagram "
            "account(s). Upgrade to connect more.",
        )


def begin_connect(db: Session, meta: MetaClient, user_id: uuid.UUID, workspace_id: uuid.UUID) -> str:
    check_account_limit(db, workspace_id)
    state = new_token()
    db.add(OAuthState(state_hash=hash_token(state), user_id=user_id, workspace_id=workspace_id,
                      expires_at=utcnow() + timedelta(minutes=10)))
    return meta.authorize_url(state, redirect_uri())


def complete_connect(db: Session, meta: MetaClient, user_id: uuid.UUID, code: str, state: str) -> InstagramAccount:
    row = db.scalar(select(OAuthState).where(OAuthState.state_hash == hash_token(state)))
    if row is None or row.used_at is not None or row.expires_at <= utcnow():
        raise ConnectError("invalid_state", "This connection link expired. Please try again.")
    if row.user_id != user_id:
        raise ConnectError("invalid_state", "This connection was started by a different user.")
    row.used_at = utcnow()  # one-time use, committed now so a failed/replayed callback cannot reuse it
    db.commit()
    workspace_id = row.workspace_id

    try:
        short = meta.exchange_code(code, redirect_uri())
        long = meta.exchange_long_lived(short.access_token)
        profile = meta.get_profile(long.access_token)
    except MetaError as err:
        raise ConnectError("meta_error", f"Instagram rejected the connection: {err}") from err

    granted = set(filter(None, (short.permissions or "").split(",")))
    required = {"instagram_business_basic", "instagram_business_manage_comments"}
    if granted and not required.issubset(granted):
        raise ConnectError("missing_permissions", "Please allow comment access when connecting Instagram.")

    account = db.scalar(select(InstagramAccount).where(InstagramAccount.ig_user_id == profile.ig_user_id))
    if account is not None and account.workspace_id != workspace_id:
        if account.status != "disconnected":
            raise ConnectError(
                "already_connected",
                "This Instagram account is connected to another CommentLink workspace. "
                "Disconnect it there first.",
            )
        # Proven ownership via fresh OAuth: drop the old workspace's disconnected record.
        audit(db, "instagram.moved_workspace", workspace_id=account.workspace_id, actor_user_id=user_id,
              target_type="instagram_account", target_id=account.id, to_workspace=workspace_id)
        db.delete(account)
        db.flush()
        account = None
    if account is None or account.status == "disconnected":
        check_account_limit(db, workspace_id)
    if account is None:
        account = InstagramAccount(workspace_id=workspace_id, ig_user_id=profile.ig_user_id)
        db.add(account)

    now = utcnow()
    account.username = profile.username
    account.account_type = profile.account_type
    account.profile_picture_url = profile.profile_picture_url
    account.encrypted_token = encrypt_secret(long.access_token)
    account.token_expires_at = now + timedelta(seconds=long.expires_in or 60 * 24 * 3600)
    account.token_refreshed_at = now
    account.scopes = short.permissions or ""
    account.status = "active"
    account.status_reason = None
    account.is_mock = meta.is_mock
    account.connected_at = now
    account.disconnected_at = None
    db.flush()
    try:
        account.webhook_subscribed = meta.subscribe_webhooks(long.access_token, profile.ig_user_id)
    except MetaError:
        account.webhook_subscribed = False
    audit(db, "instagram.connected", workspace_id=workspace_id, actor_user_id=user_id,
          target_type="instagram_account", target_id=account.id, mock=meta.is_mock)
    sync_media(db, meta, account)
    return account


def sync_media(db: Session, meta: MetaClient, account: InstagramAccount) -> int:
    if not account.encrypted_token:
        return 0
    items = meta.list_media(decrypt_secret(account.encrypted_token), account.ig_user_id, limit=50)
    existing = {
        m.meta_media_id: m
        for m in db.scalars(select(InstagramMedia).where(InstagramMedia.ig_account_id == account.id))
    }
    now = utcnow()
    for it in items:
        m = existing.get(it.id)
        if m is None:
            m = InstagramMedia(workspace_id=account.workspace_id, ig_account_id=account.id, meta_media_id=it.id)
            db.add(m)
        m.caption = it.caption
        m.media_type = it.media_type
        m.media_product_type = it.media_product_type
        m.permalink = it.permalink
        m.thumbnail_url = it.thumbnail_url
        m.media_url = it.media_url
        m.posted_at = it.timestamp
        m.fetched_at = now
    db.flush()
    return len(items)
