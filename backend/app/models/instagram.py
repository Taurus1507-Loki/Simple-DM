import uuid
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin, UTCDateTime


class InstagramAccount(IdMixin, TimestampMixin, Base):
    __tablename__ = "instagram_accounts"
    __table_args__ = (Index("ix_ig_accounts_workspace_status", "workspace_id", "status"),)

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    # One Instagram account can belong to only one workspace (prevents takeover / double-sending).
    ig_user_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    username: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    profile_picture_url: Mapped[str | None] = mapped_column(Text)
    account_type: Mapped[str | None] = mapped_column(String(32))
    encrypted_token: Mapped[str | None] = mapped_column(Text)  # Fernet ciphertext; NEVER sent to clients
    token_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    token_refreshed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    scopes: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    # active | reauth_required | disconnected
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)
    status_reason: Mapped[str | None] = mapped_column(String(500))
    is_mock: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    webhook_subscribed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Redelivered webhooks rejected by the unique constraint (observability counter).
    duplicate_webhooks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    connected_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    disconnected_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class OAuthState(IdMixin, TimestampMixin, Base):
    """One-time OAuth `state`, bound to the user + workspace that started the flow."""

    __tablename__ = "oauth_states"

    state_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class InstagramMedia(IdMixin, TimestampMixin, Base):
    __tablename__ = "instagram_media"
    __table_args__ = (
        UniqueConstraint("ig_account_id", "meta_media_id"),
        Index("ix_media_workspace", "workspace_id"),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    ig_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("instagram_accounts.id", ondelete="CASCADE"), nullable=False
    )
    meta_media_id: Mapped[str] = mapped_column(String(64), nullable=False)
    media_type: Mapped[str | None] = mapped_column(String(32))
    media_product_type: Mapped[str | None] = mapped_column(String(32))
    caption: Mapped[str | None] = mapped_column(Text)
    permalink: Mapped[str | None] = mapped_column(Text)
    thumbnail_url: Mapped[str | None] = mapped_column(Text)
    media_url: Mapped[str | None] = mapped_column(Text)
    posted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    fetched_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
