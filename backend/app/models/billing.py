import uuid
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, JSONType, TimestampMixin, UTCDateTime


class SubscriptionPlan(IdMixin, TimestampMixin, Base):
    """Admin-controlled plan catalogue. Prices and limits live ONLY here (never hardcoded)."""

    __tablename__ = "subscription_plans"

    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    price_monthly_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    price_yearly_paise: Mapped[int | None] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    dm_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    account_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    active_rule_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    history_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    features: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    is_public: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    razorpay_plan_id_monthly: Mapped[str | None] = mapped_column(String(64))
    razorpay_plan_id_yearly: Mapped[str | None] = mapped_column(String(64))


class Subscription(IdMixin, TimestampMixin, Base):
    __tablename__ = "subscriptions"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("subscription_plans.id"), nullable=False)
    # active | pending | past_due | canceled | expired
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    billing_interval: Mapped[str] = mapped_column(String(8), default="monthly", nullable=False)
    provider: Mapped[str | None] = mapped_column(String(16))
    provider_subscription_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    pending_plan_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("subscription_plans.id"))
    current_period_start: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    current_period_end: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    canceled_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    plan: Mapped[SubscriptionPlan] = relationship(foreign_keys=[plan_id], lazy="joined")


class UsageRecord(IdMixin, TimestampMixin, Base):
    """DM credits for one billing period. Reservation is an atomic conditional UPDATE."""

    __tablename__ = "usage_records"
    __table_args__ = (UniqueConstraint("workspace_id", "period_start"),)

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    period_start: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    period_end: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    dm_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    blocked: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notified_80: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notified_100: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Payment(IdMixin, TimestampMixin, Base):
    __tablename__ = "payments"
    __table_args__ = (Index("ix_payments_workspace_created", "workspace_id", "created_at"),)

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    subscription_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("subscriptions.id", ondelete="SET NULL")
    )
    plan_code: Mapped[str | None] = mapped_column(String(32))
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    provider_payment_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # captured | failed | refunded
    invoice_number: Mapped[str | None] = mapped_column(String(32), unique=True)
    failure_reason: Mapped[str | None] = mapped_column(String(255))
    paid_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class BillingEvent(IdMixin, TimestampMixin, Base):
    """Payment-provider webhook dedupe table (event id is unique)."""

    __tablename__ = "billing_events"

    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    event_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONType, nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    error: Mapped[str | None] = mapped_column(String(500))
