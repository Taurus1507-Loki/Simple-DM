"""Outbox job claiming and execution (producer/consumer over PostgreSQL).

claim_jobs() leases due rows with SELECT ... FOR UPDATE SKIP LOCKED so many workers
can poll concurrently without double-claiming. A lease that expires (worker crash)
makes the job claimable again; handlers are idempotent so re-execution is safe.
"""

import logging
import os
import socket
import uuid
from datetime import timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import SessionLocal, utcnow
from app.core.logging import log
from app.integrations.meta.client import get_meta_client
from app.models import OutboxJob
from app.services.ingest import PROCESS_COMMENT
from app.services.processor import fail_event_dead_letter, process_comment_event

logger = logging.getLogger(__name__)
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"


def claim_jobs(db: Session, limit: int = 20, worker_id: str = WORKER_ID) -> list[uuid.UUID]:
    s = get_settings()
    now = utcnow()
    stmt = (
        select(OutboxJob)
        .where(
            or_(
                (OutboxJob.state == "pending") & (OutboxJob.due_at <= now),
                (OutboxJob.state == "running") & (OutboxJob.locked_until < now),  # expired lease
            )
        )
        .order_by(OutboxJob.due_at)
        .limit(limit)
    )
    if not s.is_sqlite:
        stmt = stmt.with_for_update(skip_locked=True)
    jobs = list(db.scalars(stmt))
    for job in jobs:
        job.state = "running"
        job.locked_by = worker_id
        job.locked_until = now + timedelta(seconds=s.job_lease_seconds)
    db.commit()
    return [j.id for j in jobs]


def execute_job(job_id: uuid.UUID) -> None:
    """Run one job in its own session. Safe to call more than once for the same job."""
    s = get_settings()
    db = SessionLocal()
    try:
        job = db.get(OutboxJob, job_id)
        if job is None or job.state in ("done", "dead"):
            return
        try:
            if job.kind == PROCESS_COMMENT:
                outcome = process_comment_event(db, uuid.UUID(job.payload["event_id"]), get_meta_client())
            else:
                raise ValueError(f"unknown job kind {job.kind}")
        except Exception as exc:  # noqa: BLE001 - any failure is recorded and retried/dead-lettered
            db.rollback()
            job = db.get(OutboxJob, job_id)
            assert job is not None
            job.attempts += 1
            job.last_error = f"{type(exc).__name__}: {exc}"[:2000]
            if job.attempts >= s.job_max_attempts:
                job.state = "dead"
                job.finished_at = utcnow()
                db.commit()
                if job.kind == PROCESS_COMMENT:
                    fail_event_dead_letter(db, uuid.UUID(job.payload["event_id"]), job.last_error or "")
                log(logger, logging.ERROR, "job dead-lettered", job_id=str(job_id), kind=job.kind)
            else:
                from app.services.processor import backoff_delay

                job.state = "pending"
                job.due_at = utcnow() + timedelta(seconds=backoff_delay(job.attempts))
                job.locked_until = None
                db.commit()
                logger.exception("job failed; will retry", extra={"ctx": {"job_id": str(job_id)}})
            return

        job = db.get(OutboxJob, job_id)
        assert job is not None
        if outcome.done:
            job.state = "done"
            job.finished_at = utcnow()
            job.last_error = None
        else:
            job.state = "pending"
            job.due_at = outcome.retry_at or utcnow()
            job.last_error = outcome.note or None
        job.locked_until = None
        db.commit()
    finally:
        db.close()


def run_due_jobs(limit: int = 20) -> int:
    """Claim and execute due jobs inline (used by the worker loop, dev inline mode and tests)."""
    db = SessionLocal()
    try:
        ids = claim_jobs(db, limit)
    finally:
        db.close()
    for job_id in ids:
        execute_job(job_id)
    return len(ids)


def drain(max_rounds: int = 50) -> None:
    """Run until no due jobs remain (tests / simulator)."""
    for _ in range(max_rounds):
        if run_due_jobs() == 0:
            return
