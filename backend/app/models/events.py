import uuid
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import utcnow
from app.models.base import Base, IdMixin, JSONType, TimestampMixin, UTCDateTime


class WebhookEvent(IdMixin, TimestampMixin, Base):
    """Durable inbox: every signature-verified webhook body, kept briefly (retention job)."""

    __tablename__ = "webhook_events"
    __table_args__ = (Index("ix_webhook_events_received", "received_at"),)

    source: Mapped[str] = mapped_column(String(16), nullable=False)  # meta | razorpay
    payload: Mapped[dict] = mapped_column(JSONType, nullable=False)
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    entries_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class CommentEvent(IdMixin, TimestampMixin, Base):
    """One normalized Instagram comment. Unique per account/comment => webhook redelivery is a no-op."""

    __tablename__ = "comment_events"
    __table_args__ = (
        UniqueConstraint("ig_account_id", "comment_id"),
        Index("ix_comment_events_ws_received", "workspace_id", "received_at"),
        Index("ix_comment_events_ws_state", "workspace_id", "state"),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    ig_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("instagram_accounts.id", ondelete="CASCADE"), nullable=False
    )
    webhook_event_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("webhook_events.id", ondelete="SET NULL")
    )
    comment_id: Mapped[str] = mapped_column(String(64), nullable=False)
    parent_comment_id: Mapped[str | None] = mapped_column(String(64))
    meta_media_id: Mapped[str] = mapped_column(String(64), nullable=False)
    commenter_id: Mapped[str | None] = mapped_column(String(64))
    commenter_username: Mapped[str | None] = mapped_column(String(64))
    text: Mapped[str | None] = mapped_column(Text)  # purged by retention job
    comment_created_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    # received | matched | skipped | complete | failed
    state: Mapped[str] = mapped_column(String(16), default="received", nullable=False)
    skip_reason: Mapped[str | None] = mapped_column(String(64))
    rule_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("automation_rules.id", ondelete="SET NULL"), index=True
    )
    rule_revision: Mapped[int | None] = mapped_column(Integer)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class Delivery(IdMixin, TimestampMixin, Base):
    """Outcome of one outgoing action. Unique (event, action) => at most one logical send per action."""

    __tablename__ = "deliveries"
    __table_args__ = (
        UniqueConstraint("event_id", "action"),
        Index("ix_deliveries_ws_state", "workspace_id", "state"),
        Index("ix_deliveries_account_sent", "ig_account_id", "sent_at"),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    ig_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("instagram_accounts.id", ondelete="CASCADE"), nullable=False
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("comment_events.id", ondelete="CASCADE"), nullable=False
    )
    rule_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("automation_rules.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(16), nullable=False)  # private_reply | public_reply
    # pending | sending | accepted | retry_wait | failed | unknown | skipped
    state: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    message_text: Mapped[str | None] = mapped_column(Text)
    provider_message_id: Mapped[str | None] = mapped_column(String(128))
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(String(500))
    next_attempt_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    usage_record_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("usage_records.id", ondelete="SET NULL")
    )
    quota_state: Mapped[str | None] = mapped_column(String(16))  # reserved | used | released


class RecipientClaim(IdMixin, TimestampMixin, Base):
    """Claim that a commenter has been (or is being) messaged for a media item. Prevents duplicate DMs."""

    __tablename__ = "recipient_claims"
    __table_args__ = (UniqueConstraint("ig_account_id", "meta_media_id", "commenter_id"),)

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ig_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("instagram_accounts.id", ondelete="CASCADE"), nullable=False
    )
    meta_media_id: Mapped[str] = mapped_column(String(64), nullable=False)
    commenter_id: Mapped[str] = mapped_column(String(64), nullable=False)
    event_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("comment_events.id", ondelete="CASCADE"), nullable=False
    )


class OutboxJob(IdMixin, TimestampMixin, Base):
    """Transactional outbox + durable job record. Written in the same transaction as the event."""

    __tablename__ = "outbox_jobs"
    __table_args__ = (Index("ix_outbox_state_due", "state", "due_at"),)

    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # process_comment | ...
    payload: Mapped[dict] = mapped_column(JSONType, nullable=False)
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    # pending | running | done | dead
    state: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    due_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(UTCDateTime)
    locked_by: Mapped[str | None] = mapped_column(String(64))
    last_error: Mapped[str | None] = mapped_column(Text)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
