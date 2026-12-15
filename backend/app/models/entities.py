import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, JSONType


def utcnow() -> datetime:
    return datetime.now(UTC)


class Upload(Base):
    __tablename__ = "uploads"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(32))  # product_screen | buyer_photo
    path: Mapped[str] = mapped_column(String(512))
    mime: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(Integer)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Product(Base):
    __tablename__ = "products"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    source_url: Mapped[str | None] = mapped_column(Text)
    marketplace: Mapped[str | None] = mapped_column(String(32))
    title: Mapped[str | None] = mapped_column(String(300))
    size_text: Mapped[str | None] = mapped_column(Text)
    size_chart: Mapped[dict[str, Any] | None] = mapped_column(JSONType)
    characteristics: Mapped[str | None] = mapped_column(Text)
    details: Mapped[str | None] = mapped_column(Text)
    garment_type: Mapped[str | None] = mapped_column(String(16))  # top / bottom / full
    screen_ids: Mapped[list[str]] = mapped_column(JSONType, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BuyerInput(Base):
    __tablename__ = "buyer_inputs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    height_cm: Mapped[int] = mapped_column(Integer)
    weight_kg: Mapped[int] = mapped_column(Integer)
    chest: Mapped[int | None] = mapped_column(Integer)
    waist: Mapped[int | None] = mapped_column(Integer)
    hips: Mapped[int | None] = mapped_column(Integer)
    shoulders: Mapped[int | None] = mapped_column(Integer)  # shoulder width, cm
    sleeve_length: Mapped[int | None] = mapped_column(Integer)  # shoulder to wrist, cm
    inseam: Mapped[int | None] = mapped_column(Integer)  # inside leg, cm
    thigh: Mapped[int | None] = mapped_column(Integer)  # one leg girth, cm
    neck: Mapped[int | None] = mapped_column(Integer)  # cm
    foot_length: Mapped[float | None] = mapped_column(Float)  # heel to longest toe, cm
    foot_width: Mapped[float | None] = mapped_column(Float)  # widest part of the foot, cm
    reference_item: Mapped[str | None] = mapped_column(String(300))  # a garment that fits well
    gender: Mapped[str | None] = mapped_column(String(8))  # female / male
    body_type: Mapped[str | None] = mapped_column(String(24))  # hourglass / pear / …
    usual_size: Mapped[str | None] = mapped_column(String(64))
    fit_preference: Mapped[str | None] = mapped_column(String(16))
    description: Mapped[str | None] = mapped_column(Text)
    photo_ids: Mapped[list[str]] = mapped_column(JSONType, default=list)
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PromptTemplate(Base):
    __tablename__ = "prompt_templates"
    __table_args__ = (UniqueConstraint("key", "version", name="uq_prompt_key_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(64), index=True)
    version: Mapped[int] = mapped_column(Integer)
    system_prompt: Mapped[str] = mapped_column(Text)
    user_template: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    comment: Mapped[str | None] = mapped_column(String(500))
    created_by: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Analysis(Base):
    __tablename__ = "analyses"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"))
    buyer_input_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("buyer_inputs.id"))
    prompt_version_id: Mapped[int | None] = mapped_column(ForeignKey("prompt_templates.id"))
    model: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    result_json: Mapped[dict[str, Any] | None] = mapped_column(JSONType)
    result_text: Mapped[str | None] = mapped_column(Text)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    feedback: Mapped[str | None] = mapped_column(String(8))  # up | down
    error: Mapped[str | None] = mapped_column(Text)
    input_hash: Mapped[str] = mapped_column(String(64), index=True)
    cached: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    product: Mapped[Product] = relationship(lazy="joined")
    buyer_input: Mapped[BuyerInput] = relationship(lazy="joined")
    prompt_version: Mapped[PromptTemplate | None] = relationship(lazy="joined")


class TryOn(Base):
    """A picture of the buyer wearing the item in one size (generated in the worker)."""

    __tablename__ = "try_ons"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    analysis_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("analyses.id"), index=True)
    size: Mapped[str] = mapped_column(String(64))
    photo_id: Mapped[uuid.UUID] = mapped_column(Uuid)  # uploads.id, kind buyer_photo
    result_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)  # uploads.id, kind try_on_result
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    fit_summary: Mapped[str | None] = mapped_column(Text)  # what the picture shows, Russian
    error: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(64))
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CheckSettings(Base):
    __tablename__ = "check_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    model: Mapped[str] = mapped_column(String(64), default="claude-sonnet-5-5")
    temperature: Mapped[float] = mapped_column(Float, default=0.2)
    max_tokens: Mapped[int] = mapped_column(Integer, default=2000)
    required_fields: Mapped[list[str]] = mapped_column(
        JSONType, default=lambda: ["height", "weight", "screens_or_size_text"]
    )
    max_photos: Mapped[int] = mapped_column(Integer, default=2)
    max_screens: Mapped[int] = mapped_column(Integer, default=5)
    rate_limit_per_hour: Mapped[int] = mapped_column(Integer, default=20)
    photo_retention_days: Mapped[int] = mapped_column(Integer, default=7)
    cache_ttl_seconds: Mapped[int] = mapped_column(Integer, default=86400)
    updated_by: Mapped[str | None] = mapped_column(String(255))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class AdminUser(Base):
    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(32), default="admin")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
