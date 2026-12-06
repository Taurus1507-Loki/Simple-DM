"""User/workspace lifecycle: registration, sessions, email tokens, deletion."""

import uuid
from datetime import timedelta

from fastapi import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CSRF_COOKIE, SESSION_COOKIE
from app.core.config import get_settings
from app.core.db import utcnow
from app.core.security import decrypt_secret, hash_password, hash_token, new_token
from app.integrations.meta.client import MetaError, get_meta_client
from app.models import (
    AuthToken,
    DataDeletionRequest,
    InstagramAccount,
    User,
    UserSession,
    Workspace,
    WorkspaceMembership,
)
from app.services.audit import audit
from app.services.billing import create_free_subscription
from app.services.email import send_email


def create_user_with_workspace(db: Session, email: str, password: str, full_name: str) -> User:
    s = get_settings()
    user = User(email=email.lower().strip(), password_hash=hash_password(password), full_name=full_name.strip())
    if s.bootstrap_admin_email and user.email == s.bootstrap_admin_email.lower():
        user.is_platform_admin = True
    db.add(user)
    db.flush()
    first = full_name.strip().split(" ")[0] if full_name.strip() else "My"
    ws = Workspace(name=f"{first}'s workspace")
    db.add(ws)
    db.flush()
    db.add(WorkspaceMembership(workspace_id=ws.id, user_id=user.id, role="owner"))
    create_free_subscription(db, ws.id)
    audit(db, "user.registered", workspace_id=ws.id, actor_user_id=user.id, target_type="user", target_id=user.id)
    return user


def start_session(db: Session, user: User, response: Response, user_agent: str = "") -> None:
    s = get_settings()
    token = new_token()
    db.add(UserSession(
        user_id=user.id, token_hash=hash_token(token),
        expires_at=utcnow() + timedelta(hours=s.session_ttl_hours), user_agent=user_agent[:255],
    ))
    user.last_login_at = utcnow()
    max_age = s.session_ttl_hours * 3600
    response.set_cookie(SESSION_COOKIE, token, max_age=max_age, httponly=True, secure=s.cookie_secure,
                        samesite="lax", path="/")
    response.set_cookie(CSRF_COOKIE, new_token(16), max_age=max_age, httponly=False, secure=s.cookie_secure,
                        samesite="lax", path="/")


def end_session(db: Session, token: str | None, response: Response) -> None:
    if token:
        sess = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
        if sess:
            sess.revoked_at = utcnow()
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")


def revoke_all_sessions(db: Session, user_id: uuid.UUID) -> None:
    for sess in db.scalars(select(UserSession).where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))):
        sess.revoked_at = utcnow()


def issue_auth_token(db: Session, user: User, purpose: str, ttl: timedelta) -> str:
    token = new_token()
    db.add(AuthToken(user_id=user.id, purpose=purpose, token_hash=hash_token(token), expires_at=utcnow() + ttl))
    return token


def consume_auth_token(db: Session, token: str, purpose: str) -> User | None:
    row = db.scalar(select(AuthToken).where(AuthToken.token_hash == hash_token(token), AuthToken.purpose == purpose))
    if row is None or row.used_at is not None or row.expires_at <= utcnow():
        return None
    row.used_at = utcnow()
    return db.get(User, row.user_id)


def send_verification(db: Session, user: User) -> str:
    token = issue_auth_token(db, user, "verify_email", timedelta(hours=48))
    url = f"{get_settings().public_app_url}/verify-email?token={token}"
    send_email(user.email, "Verify your CommentLink email",
               f"Hi {user.full_name or 'there'},\n\nConfirm your email address:\n{url}\n\n"
               "This link expires in 48 hours.")
    return url


def send_password_reset(db: Session, user: User) -> str:
    token = issue_auth_token(db, user, "reset_password", timedelta(hours=1))
    url = f"{get_settings().public_app_url}/reset-password?token={token}"
    send_email(user.email, "Reset your CommentLink password",
               f"Reset your password using this link (valid for 1 hour):\n{url}\n\n"
               "If you didn't ask for this, ignore this email.")
    return url


def disconnect_instagram(db: Session, account: InstagramAccount, actor_id: uuid.UUID | None) -> None:
    """Unsubscribe webhooks (best effort), delete token, pause rules. Keeps history for the creator."""
    from app.models import AutomationRule

    if account.encrypted_token:
        try:
            get_meta_client().unsubscribe_webhooks(decrypt_secret(account.encrypted_token), account.ig_user_id)
        except MetaError:
            pass  # token may already be revoked; deleting it locally is what matters
    account.encrypted_token = None
    account.token_expires_at = None
    account.status = "disconnected"
    account.disconnected_at = utcnow()
    account.webhook_subscribed = False
    for rule in db.scalars(select(AutomationRule).where(AutomationRule.ig_account_id == account.id,
                                                        AutomationRule.status == "active")):
        rule.status = "paused"
        rule.paused_reason = "account_disconnected"
    audit(db, "instagram.disconnected", workspace_id=account.workspace_id, actor_user_id=actor_id,
          target_type="instagram_account", target_id=account.id)


def delete_workspace_data(db: Session, workspace: Workspace, actor_id: uuid.UUID | None) -> None:
    for acc in db.scalars(select(InstagramAccount).where(InstagramAccount.workspace_id == workspace.id)):
        disconnect_instagram(db, acc, actor_id)
    db.flush()
    audit(db, "workspace.deleted", actor_user_id=actor_id, target_type="workspace", target_id=workspace.id)
    db.delete(workspace)  # FK cascades remove tenant data; payments keep workspace_id=NULL (billing records)


def delete_user_account(db: Session, user: User) -> str:
    """Delete a user and every workspace they solely own. Returns a confirmation code."""
    owned = db.scalars(
        select(WorkspaceMembership).where(WorkspaceMembership.user_id == user.id, WorkspaceMembership.role == "owner")
    ).all()
    for m in owned:
        owners = db.scalar(select(func.count()).select_from(WorkspaceMembership).where(
            WorkspaceMembership.workspace_id == m.workspace_id, WorkspaceMembership.role == "owner"))
        ws = db.get(Workspace, m.workspace_id)
        if ws is not None and owners == 1:
            delete_workspace_data(db, ws, user.id)
    code = new_token(9)[:12].upper()
    db.add(DataDeletionRequest(confirmation_code=code, source="user_request", user_id=user.id,
                               status="completed", completed_at=utcnow()))
    audit(db, "user.deleted", target_type="user", target_id=user.id)
    db.delete(user)
    return code
