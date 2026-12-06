"""DEVELOPMENT-ONLY comment simulator. Disabled unless META_MODE=mock and not staging/production.

It builds a payload shaped like Meta's `comments` webhook, signs it with the app secret and
pushes it through the same signature check + ingestion + worker path as real traffic.
Results are labelled `simulated` everywhere. This is NOT a live Instagram test.
"""

import hashlib
import json
import secrets
import uuid

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import DB, CurrentTenant
from app.core.config import get_settings
from app.integrations.meta.webhooks import build_comment_payload, sign, verify_signature
from app.models import CommentEvent, Delivery, InstagramAccount, InstagramMedia
from app.services.ingest import ingest_meta_payload
from app.workers.jobs import drain

router = APIRouter(prefix="/api/v1/dev", tags=["dev"])


class SimulateIn(BaseModel):
    media_id: uuid.UUID
    text: str = Field(min_length=1, max_length=2200)
    commenter_username: str = Field(default="test_fan", max_length=30)
    commenter_id: str | None = Field(default=None, max_length=64)


def _guard() -> None:
    s = get_settings()
    if s.meta_mode != "mock" or s.is_production:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")


@router.get("/status")
def dev_status() -> dict:
    s = get_settings()
    return {"meta_mode": s.meta_mode, "payments_mode": s.payments_mode, "environment": s.environment,
            "simulator_enabled": s.meta_mode == "mock" and not s.is_production}


@router.post("/simulate-comment")
def simulate_comment(body: SimulateIn, tenant: CurrentTenant, db: DB) -> dict:
    _guard()
    media = db.scalar(select(InstagramMedia).where(InstagramMedia.id == body.media_id,
                                                   InstagramMedia.workspace_id == tenant.id))
    if media is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post not found")
    account = db.get(InstagramAccount, media.ig_account_id)
    assert account is not None
    if not account.is_mock:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The simulator only works with demo (mock) accounts")
    # Same username => same simulated Instagram-scoped id, so per-person dedupe can be demonstrated.
    commenter_id = body.commenter_id or f"sim_{hashlib.sha256(body.commenter_username.encode()).hexdigest()[:12]}"
    comment_id = f"sim_comment_{secrets.token_hex(8)}"
    payload = build_comment_payload(account.ig_user_id, media.meta_media_id, comment_id, commenter_id,
                                    body.commenter_username, body.text)
    raw = json.dumps(payload).encode()
    secret = get_settings().meta_app_secret
    assert verify_signature(raw, sign(raw, secret), secret)
    ingest_meta_payload(db, json.loads(raw), simulated=True)
    db.commit()
    drain()  # process immediately for instant feedback in development
    db.expire_all()
    ev = db.scalar(select(CommentEvent).where(CommentEvent.ig_account_id == account.id,
                                              CommentEvent.comment_id == comment_id))
    deliveries = list(db.scalars(select(Delivery).where(Delivery.event_id == ev.id))) if ev else []
    return {
        "simulated": True,
        "event_state": ev.state if ev else None,
        "skip_reason": ev.skip_reason if ev else None,
        "deliveries": [{"action": d.action, "state": d.state, "text": d.message_text, "error": d.error_message}
                       for d in deliveries],
    }
