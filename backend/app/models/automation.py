import uuid
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, TimestampMixin, UTCDateTime


class AutomationRule(IdMixin, TimestampMixin, Base):
    __tablename__ = "automation_rules"
    __table_args__ = (
        Index("ix_rules_workspace_status", "workspace_id", "status"),
        # One ACTIVE rule per media item (partial unique index: works on Postgres and SQLite).
        Index(
            "uq_rules_one_active_per_media",
            "media_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    ig_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("instagram_accounts.id", ondelete="CASCADE"), nullable=False
    )
    media_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("instagram_media.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(16), nullable=False)  # keyword | any
    match_mode: Mapped[str] = mapped_column(String(16), default="whole_word", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="paused", nullable=False)  # active|paused|archived
    dm_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    reply_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # per_media: one DM per commenter per post (default) | per_comment: one DM per comment
    dedupe_scope: Mapped[str] = mapped_column(String(16), default="per_media", nullable=False)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    paused_reason: Mapped[str | None] = mapped_column(String(255))
    activated_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    keywords: Mapped[list["AutomationKeyword"]] = relationship(
        cascade="all, delete-orphan", order_by="AutomationKeyword.keyword", lazy="selectin"
    )
    dm_template: Mapped["DmTemplate | None"] = relationship(
        cascade="all, delete-orphan", uselist=False, lazy="selectin"
    )
    reply_templates: Mapped[list["CommentReplyTemplate"]] = relationship(
        cascade="all, delete-orphan", order_by="CommentReplyTemplate.position", lazy="selectin"
    )


class AutomationKeyword(IdMixin, TimestampMixin, Base):
    __tablename__ = "automation_keywords"
    __table_args__ = (UniqueConstraint("rule_id", "normalized"),)

    rule_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("automation_rules.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    keyword: Mapped[str] = mapped_column(String(100), nullable=False)
    normalized: Mapped[str] = mapped_column(String(100), nullable=False)


class DmTemplate(IdMixin, TimestampMixin, Base):
    __tablename__ = "dm_templates"

    rule_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("automation_rules.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    link_url: Mapped[str | None] = mapped_column(Text)
    link_label: Mapped[str | None] = mapped_column(String(80))


class CommentReplyTemplate(IdMixin, TimestampMixin, Base):
    """Public reply variations; one is picked at random per reply."""

    __tablename__ = "comment_reply_templates"

    rule_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("automation_rules.id", ondelete="CASCADE"), nullable=False, index=True
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    text: Mapped[str] = mapped_column(String(300), nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
