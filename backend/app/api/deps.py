"""Request dependencies: session auth, CSRF, tenant resolution, RBAC."""

import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db, utcnow
from app.core.security import constant_time_equals, hash_token
from app.models import User, UserSession, Workspace, WorkspaceMembership

SESSION_COOKIE = "cl_session"
CSRF_COOKIE = "cl_csrf"
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

DB = Annotated[Session, Depends(get_db)]


def _unauthorized(detail: str = "Not authenticated") -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail)


def get_current_user(
    request: Request,
    db: DB,
    cl_session: Annotated[str | None, Cookie()] = None,
    cl_csrf: Annotated[str | None, Cookie()] = None,
    x_csrf_token: Annotated[str | None, Header()] = None,
) -> User:
    if not cl_session:
        raise _unauthorized()
    sess = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(cl_session)))
    if sess is None or sess.revoked_at is not None or sess.expires_at <= utcnow():
        raise _unauthorized("Session expired")
    # Double-submit CSRF check for state-changing requests authenticated by cookie.
    if request.method in UNSAFE_METHODS:
        if not cl_csrf or not x_csrf_token or not constant_time_equals(cl_csrf, x_csrf_token):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF token missing or invalid")
    user = db.get(User, sess.user_id)
    if user is None:
        raise _unauthorized()
    if user.status != "active":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account suspended")
    request.state.user_id = user.id
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_verified(user: CurrentUser) -> User:
    if user.email_verified_at is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Please verify your email address first")
    return user


@dataclass
class Tenant:
    """The authenticated user's workspace. Derived from membership, never trusted from the client."""

    user: User
    workspace: Workspace
    role: str

    @property
    def id(self) -> uuid.UUID:
        return self.workspace.id


def get_tenant(
    db: DB,
    user: CurrentUser,
    x_workspace_id: Annotated[str | None, Header()] = None,
) -> Tenant:
    q = select(WorkspaceMembership).where(WorkspaceMembership.user_id == user.id)
    if x_workspace_id:
        try:
            q = q.where(WorkspaceMembership.workspace_id == uuid.UUID(x_workspace_id))
        except ValueError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid workspace id") from exc
    membership = db.scalars(q.order_by(WorkspaceMembership.created_at)).first()
    if membership is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    ws = db.get(Workspace, membership.workspace_id)
    assert ws is not None
    if ws.status == "suspended":
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Workspace suspended: {ws.suspended_reason or ''}")
    return Tenant(user=user, workspace=ws, role=membership.role)


CurrentTenant = Annotated[Tenant, Depends(get_tenant)]
VerifiedUser = Annotated[User, Depends(require_verified)]


def require_owner(tenant: CurrentTenant) -> Tenant:
    if tenant.role != "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the workspace owner can do this")
    return tenant


OwnerTenant = Annotated[Tenant, Depends(require_owner)]


def require_admin(user: CurrentUser) -> User:
    if not user.is_platform_admin:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")  # do not reveal admin surface
    return user


AdminUser = Annotated[User, Depends(require_admin)]
