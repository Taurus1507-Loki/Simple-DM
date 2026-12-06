"""Comment event processor: rule evaluation + delivery state machine.

Event:   received -> matched | skipped -> complete | failed
Action:  pending -> sending -> accepted
                            -> retry_wait -> sending ...
                            -> failed | unknown
                 -> skipped

Guarantees (at-least-once processing, at-most-once logical send):
- Phase A (one transaction, no network): evaluate, claim recipient, reserve credit,
  create delivery rows. Committed BEFORE any Meta call.
- Phase B: each send is a compare-and-set pending->sending (commit), then the network
  call, then the outcome (commit). A crash after "sending" is never auto-resent: the
  next run marks it UNKNOWN (conservative handling of ambiguous sends, ADR-004).
- The public "check your DM" reply is sent only after the private reply was ACCEPTED.
"""

import logging
import random
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import utcnow
from app.core.logging import log
from app.core.security import decrypt_secret
from app.integrations.meta.client import MetaClient, MetaError, MetaErrorKind
from app.models import (
    AutomationRule,
    CommentEvent,
    Delivery,
    InstagramAccount,
    InstagramMedia,
    RecipientClaim,
    Workspace,
)
from app.services import billing
from app.services.matching import CommentSpec, MatchMode, RuleSpec, TriggerType, evaluate, render_dm
from app.services.platform import is_enabled

logger = logging.getLogger(__name__)

PRIVATE = "private_reply"
PUBLIC = "public_reply"
TERMINAL = {"accepted", "failed", "unknown", "skipped"}


@dataclass
class Outcome:
    done: bool
    retry_at: datetime | None = None
    note: str = ""

    @classmethod
    def finished(cls, note: str = "") -> "Outcome":
        return cls(done=True, note=note)

    @classmethod
    def retry(cls, at: datetime, note: str = "") -> "Outcome":
        return cls(done=False, retry_at=at, note=note)


def backoff_delay(attempt: int, retry_after: float | None = None) -> float:
    """Exponential backoff with full jitter, capped at 15 minutes; honors Retry-After."""
    base = min(900.0, 5.0 * (2 ** max(0, attempt - 1)))
    delay = random.uniform(base / 2, base)
    return max(delay, retry_after or 0.0)


def _skip(db: Session, event: CommentEvent, reason: str) -> Outcome:
    event.state = "skipped"
    event.skip_reason = reason
    event.processed_at = utcnow()
    db.commit()
    return Outcome.finished(reason)


def _rule_spec(rule: AutomationRule, media: InstagramMedia) -> RuleSpec:
    return RuleSpec(
        media_id=media.meta_media_id,
        trigger_type=TriggerType(rule.trigger_type),
        match_mode=MatchMode(rule.match_mode),
        keywords=tuple(k.keyword for k in rule.keywords),
        enabled=rule.status == "active",
    )


# ----------------------------------------------------------------------------- phase A


def _phase_a(db: Session, event: CommentEvent, account: InstagramAccount) -> Outcome | None:
    """Evaluate + claim + reserve. Returns an Outcome if processing ends here."""
    s = get_settings()
    media = db.scalar(
        select(InstagramMedia).where(
            InstagramMedia.ig_account_id == account.id,
            InstagramMedia.meta_media_id == event.meta_media_id,
        )
    )
    rule = None
    if media is not None:
        rule = db.scalar(
            select(AutomationRule).where(
                AutomationRule.media_id == media.id,
                AutomationRule.workspace_id == event.workspace_id,  # tenant scoping, defense in depth
                AutomationRule.status == "active",
            )
        )
    result = evaluate(
        _rule_spec(rule, media) if rule and media else None,
        CommentSpec(account.ig_user_id, event.meta_media_id, event.comment_id, event.commenter_id, event.text),
    )
    if not result.matched:
        return _skip(db, event, result.reason.value if result.reason else "no_match")
    assert rule is not None

    commented_at = event.comment_created_at or event.received_at
    if utcnow() - commented_at > timedelta(days=s.private_reply_window_days):
        return _skip(db, event, "reply_window_expired")
    will_dm = rule.dm_enabled and rule.dm_template is not None
    will_reply = rule.reply_enabled and bool(rule.reply_templates)
    if not (will_dm or will_reply):
        return _skip(db, event, "no_actions_enabled")

    # 1) Recipient claim (one DM per commenter per media). No reliable commenter id => per-comment only.
    if rule.dedupe_scope == "per_media" and event.commenter_id:
        try:
            with db.begin_nested():
                db.add(RecipientClaim(
                    workspace_id=event.workspace_id, ig_account_id=account.id,
                    meta_media_id=event.meta_media_id, commenter_id=event.commenter_id, event_id=event.id,
                ))
                db.flush()
        except IntegrityError:
            event.rule_id, event.rule_revision = rule.id, rule.revision
            return _skip(db, event, "duplicate_recipient")

    # 2) Atomic credit reservation.
    usage = billing.current_usage(db, event.workspace_id)
    if not billing.reserve_credit(db, usage.id):
        billing.count_blocked(db, usage.id)
        db.execute(
            RecipientClaim.__table__.delete().where(RecipientClaim.event_id == event.id)
        )  # free the claim so the commenter can be served after an upgrade
        event.rule_id, event.rule_revision = rule.id, rule.revision
        return _skip(db, event, "quota_exhausted")

    # 3) Delivery rows (unique per event/action).
    if will_dm:
        assert rule.dm_template is not None
        db.add(Delivery(
            workspace_id=event.workspace_id, ig_account_id=account.id, event_id=event.id, rule_id=rule.id,
            action=PRIVATE,
            message_text=render_dm(rule.dm_template.message, rule.dm_template.link_url,
                                   rule.dm_template.link_label),
            usage_record_id=usage.id, quota_state="reserved",
        ))
    if will_reply:
        owns_credit = not will_dm
        db.add(Delivery(
            workspace_id=event.workspace_id, ig_account_id=account.id, event_id=event.id, rule_id=rule.id,
            action=PUBLIC,
            message_text=random.choice(rule.reply_templates).text,
            usage_record_id=usage.id if owns_credit else None,
            quota_state="reserved" if owns_credit else None,
        ))
    event.state = "matched"
    event.rule_id, event.rule_revision = rule.id, rule.revision
    try:
        db.commit()
    except IntegrityError:
        # Another worker already processed phase A for this event (lease overlap). Its rows win.
        db.rollback()
        return None
    return None


# ----------------------------------------------------------------------------- phase B


def _release(db: Session, d: Delivery) -> None:
    if d.quota_state == "reserved" and d.usage_record_id:
        billing.release_credit(db, d.usage_record_id)
        d.quota_state = "released"


def _finish(db: Session, d: Delivery, state: str, code: str | None = None, message: str | None = None) -> None:
    d.state = state
    d.error_code = code
    d.error_message = (message or "")[:500] or None
    d.next_attempt_at = None
    if state in ("failed", "skipped"):
        _release(db, d)  # known non-send: return the credit
    # "unknown" keeps its reservation until reconciled (we cannot prove it was not sent)


def _account_rate_limited(db: Session, account_id: uuid.UUID) -> bool:
    s = get_settings()
    since = utcnow() - timedelta(hours=1)
    sent = db.scalar(
        select(func.count()).select_from(Delivery).where(
            Delivery.ig_account_id == account_id, Delivery.sent_at >= since
        )
    ) or 0
    return sent >= s.meta_max_sends_per_account_per_hour


def _send_one(
    db: Session, d: Delivery, event: CommentEvent, account: InstagramAccount, meta: MetaClient
) -> Outcome | None:
    """Attempt one delivery. Returns Outcome.retry if the job must come back later."""
    s = get_settings()
    if d.state == "sending":
        # We crashed (or lost the lease) mid-send last time: never resend automatically.
        _finish(db, d, "unknown", "interrupted_send", "Worker stopped during send; not retried to avoid duplicates")
        db.commit()
        return None
    if d.state == "retry_wait" and d.next_attempt_at and d.next_attempt_at > utcnow():
        return Outcome.retry(d.next_attempt_at, "waiting for backoff")

    # Re-check state right before every external call (pause / disconnect / suspension / kill switch).
    db.refresh(account)
    rule = db.get(AutomationRule, d.rule_id) if d.rule_id else None
    workspace = db.get(Workspace, event.workspace_id)
    if rule is None or rule.status != "active":
        _finish(db, d, "skipped", "rule_paused", "Automation was paused or deleted before sending")
        db.commit()
        return None
    if account.status != "active" or not account.encrypted_token:
        _finish(db, d, "skipped", "account_inactive", f"Instagram account is {account.status}")
        db.commit()
        return None
    if workspace is None or workspace.status != "active":
        _finish(db, d, "skipped", "workspace_suspended")
        db.commit()
        return None
    if not is_enabled(db, "sending_enabled"):
        return Outcome.retry(utcnow() + timedelta(minutes=5), "global sending paused (kill switch)")
    if _account_rate_limited(db, account.id):
        return Outcome.retry(utcnow() + timedelta(minutes=2), "per-account hourly send ceiling reached")

    # Compare-and-set to SENDING; only one worker can win.
    won = db.execute(
        update(Delivery)
        .where(Delivery.id == d.id, Delivery.state.in_(("pending", "retry_wait")))
        .values(state="sending", attempts=Delivery.attempts + 1, updated_at=utcnow())
    ).rowcount
    db.commit()
    if won != 1:
        return None
    db.refresh(d)

    token = decrypt_secret(account.encrypted_token)
    try:
        if d.action == PRIVATE:
            res = meta.send_private_reply(token, account.ig_user_id, event.comment_id, d.message_text or "")
        else:
            res = meta.reply_to_comment(token, event.comment_id, d.message_text or "")
    except MetaError as err:
        return _handle_error(db, d, account, err, s.job_max_attempts)

    d.state = "accepted"
    d.provider_message_id = res.provider_id
    d.sent_at = utcnow()
    d.error_code = d.error_message = None
    if d.quota_state == "reserved" and d.usage_record_id:
        billing.commit_credit(db, d.usage_record_id)
        d.quota_state = "used"
    db.commit()
    log(logger, logging.INFO, "delivery accepted", delivery_id=str(d.id), action=d.action,
        workspace_id=str(d.workspace_id), mock=meta.is_mock)
    return None


def _handle_error(
    db: Session, d: Delivery, account: InstagramAccount, err: MetaError, max_attempts: int
) -> Outcome | None:
    log(logger, logging.WARNING, "delivery error", delivery_id=str(d.id), kind=err.kind.value,
        status=err.status, code=err.code, attempt=d.attempts)
    if err.kind in (MetaErrorKind.RETRYABLE, MetaErrorKind.RATE_LIMITED):
        if d.attempts >= max_attempts:
            _finish(db, d, "failed", f"max_attempts:{err.code or err.status}", str(err))
            db.commit()
            return None
        at = utcnow() + timedelta(seconds=backoff_delay(d.attempts, err.retry_after))
        d.state, d.next_attempt_at = "retry_wait", at
        d.error_code, d.error_message = str(err.code or err.status or err.kind.value), str(err)[:500]
        db.commit()
        return Outcome.retry(at, f"{err.kind.value} retry")
    if err.kind is MetaErrorKind.AUTH:
        account.status = "reauth_required"
        account.status_reason = "Instagram rejected the access token. Please reconnect."
        _finish(db, d, "failed", f"auth:{err.code or err.status}", str(err))
        db.commit()
        return None
    if err.kind is MetaErrorKind.AMBIGUOUS:
        _finish(db, d, "unknown", "ambiguous_timeout", str(err))
        db.commit()
        return None
    _finish(db, d, "failed", f"meta:{err.code or err.status}", str(err))
    db.commit()
    return None


def _finalize_event(db: Session, event: CommentEvent, deliveries: list[Delivery]) -> None:
    private = next((d for d in deliveries if d.action == PRIVATE), None)
    if private is not None and private.state != "accepted":
        event.state = "failed"
        event.skip_reason = f"dm_{private.state}"
    else:
        event.state = "complete"
    event.processed_at = utcnow()
    db.commit()


def process_comment_event(db: Session, event_id: uuid.UUID, meta: MetaClient) -> Outcome:
    event = db.get(CommentEvent, event_id)
    if event is None:
        return Outcome.finished("event_missing")
    if event.state in ("skipped", "complete", "failed"):
        return Outcome.finished("already_processed")
    account = db.get(InstagramAccount, event.ig_account_id)
    if account is None or account.workspace_id != event.workspace_id:
        return _skip(db, event, "account_missing")
    if account.status == "disconnected":
        return _skip(db, event, "account_disconnected")

    if event.state == "received":
        out = _phase_a(db, event, account)
        if out is not None:
            return out
        db.refresh(event)
        if event.state in ("skipped", "complete", "failed"):
            return Outcome.finished("already_processed")

    deliveries = list(db.scalars(select(Delivery).where(Delivery.event_id == event.id)))
    by_action = {d.action: d for d in deliveries}
    private, public = by_action.get(PRIVATE), by_action.get(PUBLIC)

    if private is not None and private.state not in TERMINAL:
        out = _send_one(db, private, event, account, meta)
        if out is not None:
            return out
        db.refresh(private)

    if public is not None and public.state not in TERMINAL:
        if private is not None and private.state != "accepted":
            # Never say "check your DM" when the DM was not accepted.
            _finish(db, public, "skipped", "dm_not_accepted", "Private reply did not succeed")
            db.commit()
        else:
            out = _send_one(db, public, event, account, meta)
            if out is not None:
                return out

    deliveries = list(db.scalars(select(Delivery).where(Delivery.event_id == event.id)))
    if all(d.state in TERMINAL for d in deliveries):
        _finalize_event(db, event, deliveries)
        return Outcome.finished(event.state)
    return Outcome.retry(utcnow() + timedelta(seconds=30), "deliveries pending")


def fail_event_dead_letter(db: Session, event_id: uuid.UUID, reason: str) -> None:
    """Called when the job is dead-lettered: release reservations of deliveries that never started."""
    event = db.get(CommentEvent, event_id)
    if event is None:
        return
    for d in db.scalars(select(Delivery).where(Delivery.event_id == event_id)):
        if d.state in ("pending", "retry_wait"):
            _finish(db, d, "failed", "dead_letter", reason)
        elif d.state == "sending":
            _finish(db, d, "unknown", "dead_letter", reason)
    if event.state not in ("skipped", "complete"):
        event.state = "failed"
        event.skip_reason = "dead_letter"
        event.processed_at = utcnow()
    db.commit()
