from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import DB, CurrentUser
from app.core.config import get_settings
from app.core.db import utcnow
from app.core.rate_limit import rate_limit
from app.core.security import hash_password, needs_rehash, verify_password
from app.models import User, Workspace, WorkspaceMembership
from app.services import accounts
from app.services.audit import audit
from app.services.platform import is_enabled

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

Password = Annotated[str, Field(min_length=10, max_length=128)]


class RegisterIn(BaseModel):
    email: EmailStr
    password: Password
    full_name: str = Field(default="", max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class ResetIn(TokenIn):
    password: Password


class EmailIn(BaseModel):
    email: EmailStr


class ProfileIn(BaseModel):
    full_name: str = Field(max_length=120)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: Password


class DeleteAccountIn(BaseModel):
    password: str = Field(max_length=128)
    confirm: str = Field(pattern="^DELETE$")


def user_out(db: DB, user: User) -> dict:
    rows = db.execute(
        select(Workspace, WorkspaceMembership.role)
        .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
        .where(WorkspaceMembership.user_id == user.id)
        .order_by(WorkspaceMembership.created_at)
    ).all()
    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "email_verified": user.email_verified_at is not None,
        "is_platform_admin": user.is_platform_admin,
        "workspaces": [
            {"id": str(ws.id), "name": ws.name, "role": role, "status": ws.status,
             "onboarding_completed": ws.onboarding_completed}
            for ws, role in rows
        ],
    }


def _dev_link(url: str) -> str | None:
    s = get_settings()
    return url if (s.email_mode == "console" and not s.is_production) else None


@router.post("/register", status_code=201, dependencies=[Depends(rate_limit("register", 5, 60))])
def register(body: RegisterIn, request: Request, response: Response, db: DB) -> dict:
    if not is_enabled(db, "registration_enabled"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Registration is currently invite-only")
    try:
        user = accounts.create_user_with_workspace(db, body.email, body.password, body.full_name)
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists") from exc
    url = accounts.send_verification(db, user)
    accounts.start_session(db, user, response, request.headers.get("user-agent", ""))
    db.commit()
    return {"user": user_out(db, user), "dev_verification_url": _dev_link(url)}


@router.post("/login", dependencies=[Depends(rate_limit("login", 10, 60))])
def login(body: LoginIn, request: Request, response: Response, db: DB) -> dict:
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    # Same error for unknown email and wrong password (no account enumeration).
    if user is None or not user.password_hash or not verify_password(user.password_hash, body.password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if user.status != "active":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is suspended. Contact support.")
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    accounts.start_session(db, user, response, request.headers.get("user-agent", ""))
    audit(db, "user.login", actor_user_id=user.id, target_type="user", target_id=user.id)
    db.commit()
    return {"user": user_out(db, user)}


@router.post("/logout")
def logout(response: Response, db: DB, cl_session: Annotated[str | None, Cookie()] = None) -> dict:
    accounts.end_session(db, cl_session, response)
    db.commit()
    return {"ok": True}


@router.get("/me")
def me(user: CurrentUser, db: DB) -> dict:
    return user_out(db, user)


@router.patch("/me")
def update_profile(body: ProfileIn, user: CurrentUser, db: DB) -> dict:
    user.full_name = body.full_name.strip()
    db.commit()
    return user_out(db, user)


@router.post("/verify-email")
def verify_email(body: TokenIn, db: DB) -> dict:
    user = accounts.consume_auth_token(db, body.token, "verify_email")
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This verification link is invalid or has expired")
    user.email_verified_at = user.email_verified_at or utcnow()
    db.commit()
    return {"ok": True}


@router.post("/resend-verification", dependencies=[Depends(rate_limit("resend", 3, 300))])
def resend_verification(user: CurrentUser, db: DB) -> dict:
    if user.email_verified_at:
        return {"ok": True, "dev_verification_url": None}
    url = accounts.send_verification(db, user)
    db.commit()
    return {"ok": True, "dev_verification_url": _dev_link(url)}


@router.post("/forgot-password", dependencies=[Depends(rate_limit("forgot", 5, 300))])
def forgot_password(body: EmailIn, db: DB) -> dict:
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    url = None
    if user is not None and user.status == "active":
        url = accounts.send_password_reset(db, user)
        db.commit()
    # Always the same response (no account enumeration).
    return {"ok": True, "dev_reset_url": _dev_link(url) if url else None}


@router.post("/reset-password", dependencies=[Depends(rate_limit("reset", 10, 300))])
def reset_password(body: ResetIn, db: DB) -> dict:
    user = accounts.consume_auth_token(db, body.token, "reset_password")
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This reset link is invalid or has expired")
    user.password_hash = hash_password(body.password)
    user.email_verified_at = user.email_verified_at or utcnow()  # they proved inbox ownership
    accounts.revoke_all_sessions(db, user.id)
    audit(db, "user.password_reset", actor_user_id=user.id, target_type="user", target_id=user.id)
    db.commit()
    return {"ok": True}


@router.post("/change-password")
def change_password(body: ChangePasswordIn, user: CurrentUser, db: DB) -> dict:
    if not user.password_hash or not verify_password(user.password_hash, body.current_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    user.password_hash = hash_password(body.new_password)
    audit(db, "user.password_changed", actor_user_id=user.id, target_type="user", target_id=user.id)
    db.commit()
    return {"ok": True}


@router.post("/delete-account")
def delete_account(body: DeleteAccountIn, response: Response, user: CurrentUser, db: DB) -> dict:
    if not user.password_hash or not verify_password(user.password_hash, body.password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Password is incorrect")
    code = accounts.delete_user_account(db, user)
    db.commit()
    accounts.end_session(db, None, response)
    return {"ok": True, "confirmation_code": code}
