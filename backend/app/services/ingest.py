"""Webhook ingestion: store raw body + normalized events + outbox jobs in ONE transaction.

The HTTP handler returns 200 only after this commits. If the DB is down the handler
returns 5xx and Meta retries (Meta retries failed deliveries for up to ~36h).
Duplicate deliveries hit the (ig_account_id, comment_id) unique constraint and are no-ops.
"""

import logging
from dataclasses import dataclass

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.db import utcnow
from app.core.logging import log
from app.integrations.meta.webhooks import parse_comment_changes
from app.models import CommentEvent, InstagramAccount, OutboxJob, WebhookEvent

logger = logging.getLogger(__name__)

PROCESS_COMMENT = "process_comment"


@dataclass
class IngestResult:
    stored: int = 0
    duplicates: int = 0
    unknown_account: int = 0


def ingest_meta_payload(db: Session, payload: dict, *, simulated: bool = False) -> IngestResult:
    result = IngestResult()
    comments = parse_comment_changes(payload)
    raw = WebhookEvent(source="meta", payload=payload, entries_count=len(payload.get("entry") or []))
    db.add(raw)
    db.flush()

    for c in comments:
        account = db.scalar(select(InstagramAccount).where(InstagramAccount.ig_user_id == c.ig_account_id))
        if account is None or account.status == "disconnected":
            result.unknown_account += 1
            continue
        event = CommentEvent(
            workspace_id=account.workspace_id,
            ig_account_id=account.id,
            webhook_event_id=raw.id,
            comment_id=c.comment_id,
            parent_comment_id=c.parent_id,
            meta_media_id=c.media_id,
            commenter_id=c.commenter_id,
            commenter_username=c.commenter_username,
            text=c.text,
            comment_created_at=c.created_at,
            received_at=utcnow(),
            is_simulated=simulated,
        )
        try:
            with db.begin_nested():  # SAVEPOINT: a duplicate must not roll back the whole batch
                db.add(event)
                db.flush()
                db.add(
                    OutboxJob(
                        kind=PROCESS_COMMENT,
                        payload={"event_id": str(event.id)},
                        workspace_id=account.workspace_id,
                        due_at=utcnow(),
                    )
                )
                db.flush()
            result.stored += 1
        except IntegrityError:
            result.duplicates += 1
            db.execute(
                update(InstagramAccount)
                .where(InstagramAccount.id == account.id)
                .values(duplicate_webhooks=InstagramAccount.duplicate_webhooks + 1)
            )

    log(logger, logging.INFO, "meta webhook ingested", stored=result.stored,
        duplicates=result.duplicates, unknown_account=result.unknown_account, simulated=simulated)
    return result
