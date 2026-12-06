"""Periodic maintenance: token refresh, retention purge, stale reservation reconciliation."""

import logging
from datetime import timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import utcnow
from app.core.logging import log
from app.core.security import decrypt_secret, encrypt_secret
from app.integrations.meta.client import MetaError, MetaErrorKind, get_meta_client
from app.models import (
    CommentEvent,
    InstagramAccount,
    OAuthState,
    OutboxJob,
    UserSession,
    WebhookEvent,
)

logger = logging.getLogger(__name__)


def refresh_expiring_tokens(db: Session) -> int:
    """Refresh long-lived tokens 10 days before expiry (Meta: token must be >24h old and unexpired)."""
    now = utcnow()
    meta = get_meta_client()
    accounts = db.scalars(
        select(InstagramAccount).where(
            InstagramAccount.status == "active",
            InstagramAccount.encrypted_token.is_not(None),
            InstagramAccount.token_expires_at <= now + timedelta(days=10),
        )
    ).all()
    refreshed = 0
    for acc in accounts:
        if acc.token_expires_at and acc.token_expires_at <= now:
            acc.status = "reauth_required"
            acc.status_reason = "Instagram access expired. Please reconnect."
            continue
        if acc.token_refreshed_at and now - acc.token_refreshed_at < timedelta(hours=24):
            continue
        try:
            res = meta.refresh_token(decrypt_secret(acc.encrypted_token or ""))
        except MetaError as err:
            if err.kind in (MetaErrorKind.AUTH, MetaErrorKind.PERMANENT):
                acc.status = "reauth_required"
                acc.status_reason = "Instagram access could not be renewed. Please reconnect."
            log(logger, logging.WARNING, "token refresh failed", account_id=str(acc.id), kind=err.kind.value)
            continue
        acc.encrypted_token = encrypt_secret(res.access_token)
        acc.token_expires_at = now + timedelta(seconds=res.expires_in or 60 * 24 * 3600)
        acc.token_refreshed_at = now
        refreshed += 1
    db.commit()
    return refreshed


def purge_retention(db: Session) -> dict[str, int]:
    """Delete raw webhook bodies after N days; scrub comment text/usernames after activity retention."""
    s = get_settings()
    now = utcnow()
    raw = db.execute(
        delete(WebhookEvent).where(WebhookEvent.received_at < now - timedelta(days=s.retention_raw_webhook_days))
    ).rowcount
    scrubbed = db.execute(
        update(CommentEvent)
        .where(
            CommentEvent.received_at < now - timedelta(days=s.retention_activity_days),
            CommentEvent.text.is_not(None),
        )
        .values(text=None, commenter_username=None)
    ).rowcount
    jobs = db.execute(
        delete(OutboxJob).where(OutboxJob.state == "done", OutboxJob.finished_at < now - timedelta(days=14))
    ).rowcount
    states = db.execute(delete(OAuthState).where(OAuthState.expires_at < now - timedelta(days=1))).rowcount
    sessions = db.execute(delete(UserSession).where(UserSession.expires_at < now - timedelta(days=1))).rowcount
    db.commit()
    return {"raw_webhooks": raw, "comments_scrubbed": scrubbed, "jobs": jobs, "oauth_states": states,
            "sessions": sessions}


def run_maintenance(db: Session) -> None:
    try:
        n = refresh_expiring_tokens(db)
        stats = purge_retention(db)
        log(logger, logging.INFO, "maintenance complete", tokens_refreshed=n, **stats)
    except Exception:  # noqa: BLE001
        db.rollback()
        logger.exception("maintenance failed")
