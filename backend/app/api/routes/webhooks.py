"""Inbound webhooks from Meta and the payment provider. Signatures verified over RAW bytes."""

import base64
import hashlib
import hmac
import json
import logging

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, Response, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DB
from app.core.config import get_settings
from app.core.db import utcnow
from app.core.rate_limit import rate_limit
from app.core.security import constant_time_equals, new_token
from app.integrations.meta.webhooks import verify_signature
from app.integrations.payments.provider import verify_razorpay_signature
from app.models import DataDeletionRequest, InstagramAccount
from app.services import accounts as account_svc
from app.services.ingest import ingest_meta_payload
from app.services.payments import handle_billing_event

router = APIRouter(tags=["webhooks"])
logger = logging.getLogger(__name__)
MAX_BODY = 1_000_000


@router.get("/webhooks/meta", response_class=PlainTextResponse)
def meta_verify(
    hub_mode: str = Query(alias="hub.mode", default=""),
    hub_verify_token: str = Query(alias="hub.verify_token", default=""),
    hub_challenge: str = Query(alias="hub.challenge", default=""),
) -> str:
    if hub_mode == "subscribe" and constant_time_equals(hub_verify_token, get_settings().meta_verify_token):
        return hub_challenge
    raise HTTPException(status.HTTP_403_FORBIDDEN, "Verification failed")


@router.post("/webhooks/meta", dependencies=[Depends(rate_limit("meta_webhook", 3000, 60))])
async def meta_receive(request: Request, db: DB) -> Response:
    raw = await request.body()
    if len(raw) > MAX_BODY:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Payload too large")
    if not verify_signature(raw, request.headers.get("X-Hub-Signature-256"), get_settings().meta_app_secret):
        logger.warning("meta webhook rejected: bad signature")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid signature")
    try:
        payload = json.loads(raw)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid JSON") from exc
    try:
        ingest_meta_payload(db, payload)
        db.commit()  # acknowledge ONLY after durable storage
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("meta webhook storage failed; returning 503 so Meta retries")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Temporarily unavailable") from exc
    return Response(status_code=200)


@router.post("/webhooks/razorpay")
async def razorpay_receive(request: Request, db: DB) -> dict:
    raw = await request.body()
    if len(raw) > MAX_BODY:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Payload too large")
    if not verify_razorpay_signature(raw, request.headers.get("X-Razorpay-Signature"),
                                     get_settings().razorpay_webhook_secret):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid signature")
    payload = json.loads(raw)
    event_id = request.headers.get("X-Razorpay-Event-Id") or hashlib.sha256(raw).hexdigest()
    result = handle_billing_event(db, "razorpay", event_id, payload)
    db.commit()
    return {"status": result}


# ------------------------------------------------- Meta deauthorize / data deletion callbacks


def _parse_signed_request(signed_request: str, secret: str) -> dict | None:
    """Meta signed_request: base64url(sig).base64url(json), sig = HMAC-SHA256(payload, app secret)."""
    try:
        sig_b64, payload_b64 = signed_request.split(".", 1)
        pad = lambda s: s + "=" * (-len(s) % 4)  # noqa: E731
        sig = base64.urlsafe_b64decode(pad(sig_b64))
        expected = hmac.new(secret.encode(), payload_b64.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(sig, expected):
            return None
        return json.loads(base64.urlsafe_b64decode(pad(payload_b64)))
    except (ValueError, TypeError):
        return None


def _deauthorize_account(db: DB, ig_user_id: str) -> None:
    acc = db.scalar(select(InstagramAccount).where(InstagramAccount.ig_user_id == ig_user_id))
    if acc is not None and acc.status != "disconnected":
        account_svc.disconnect_instagram(db, acc, None)


@router.post("/webhooks/meta/deauthorize")
def meta_deauthorize(db: DB, signed_request: str = Form(...)) -> dict:
    data = _parse_signed_request(signed_request, get_settings().meta_app_secret)
    if data is None or not data.get("user_id"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid signed_request")
    _deauthorize_account(db, str(data["user_id"]))
    db.commit()
    return {"ok": True}


@router.post("/webhooks/meta/data-deletion")
def meta_data_deletion(db: DB, signed_request: str = Form(...)) -> dict:
    data = _parse_signed_request(signed_request, get_settings().meta_app_secret)
    if data is None or not data.get("user_id"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid signed_request")
    ig_user_id = str(data["user_id"])
    acc = db.scalar(select(InstagramAccount).where(InstagramAccount.ig_user_id == ig_user_id))
    if acc is not None:
        account_svc.disconnect_instagram(db, acc, None)
        db.flush()
        db.delete(acc)  # cascades media, rules, events and deliveries for this account
    code = new_token(9)[:12].upper()
    db.add(DataDeletionRequest(confirmation_code=code, source="meta_callback", ig_user_id=ig_user_id,
                               status="completed", completed_at=utcnow()))
    db.commit()
    url = f"{get_settings().public_app_url}/data-deletion?code={code}"
    return {"url": url, "confirmation_code": code}


@router.get("/api/v1/data-deletion/{code}", dependencies=[Depends(rate_limit("deletion_status", 30, 60))])
def deletion_status(code: str, db: DB) -> dict:
    row = db.scalar(select(DataDeletionRequest).where(DataDeletionRequest.confirmation_code == code[:32]))
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown confirmation code")
    return {"status": row.status, "completed_at": row.completed_at}
