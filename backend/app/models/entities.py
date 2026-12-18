from __future__ import annotations
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any
from sqlalchemy import DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, CheckConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDPrimaryKey

class Publisher(UUIDPrimaryKey, Base):
    __tablename__ = "publishers"
    __table_args__ = (UniqueConstraint("domain", name="uq_publishers_domain"),)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    domain: Mapped[str] = mapped_column(String(255), nullable=False)
    country_code: Mapped[str] = mapped_column(String(2), default="AR", server_default="AR", nullable=False)
    category: Mapped[str | None] = mapped_column(String(120))
    monitoring_status: Mapped[str] = mapped_column(String(30), default="active", server_default="active", nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=2, server_default="2", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    extra_data: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    pages: Mapped[list[PublisherPage]] = relationship(back_populates="publisher", passive_deletes=True)

class PublisherPage(UUIDPrimaryKey, Base):
    __tablename__ = "publisher_pages"
    __table_args__ = (UniqueConstraint("normalized_url", name="uq_publisher_pages_normalized_url"),)
    publisher_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("native_hunter.publishers.id", ondelete="RESTRICT"), nullable=False, index=True)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_url: Mapped[str] = mapped_column(Text, nullable=False)
    page_type: Mapped[str | None] = mapped_column(String(60))
    category: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(30), default="pending", server_default="pending", nullable=False)
    crawl_frequency_minutes: Mapped[int] = mapped_column(Integer, default=1440, server_default="1440", nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=2, server_default="2", nullable=False)
    last_visited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_visit_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    publisher: Mapped[Publisher] = relationship(back_populates="pages")

class AdNetwork(UUIDPrimaryKey, Base):
    __tablename__ = "ad_networks"
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    website: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="active", server_default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class Advertiser(UUIDPrimaryKey, Base):
    __tablename__ = "advertisers"
    name: Mapped[str | None] = mapped_column(String(200))
    website: Mapped[str | None] = mapped_column(Text)
    country_code: Mapped[str | None] = mapped_column(String(2))
    identification_confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    identification_source: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

class Offer(UUIDPrimaryKey, Base):
    __tablename__ = "offers"
    advertiser_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("native_hunter.advertisers.id", ondelete="SET NULL"), index=True)
    name: Mapped[str | None] = mapped_column(String(250))
    vertical: Mapped[str | None] = mapped_column(String(120), index=True)
    subvertical: Mapped[str | None] = mapped_column(String(120))
    product_type: Mapped[str | None] = mapped_column(String(120))
    country_code: Mapped[str | None] = mapped_column(String(2))
    funnel_type: Mapped[str | None] = mapped_column(String(100))
    angle: Mapped[str | None] = mapped_column(Text)
    promise: Mapped[str | None] = mapped_column(Text)
    primary_domain: Mapped[str | None] = mapped_column(String(255), index=True)
    status: Mapped[str] = mapped_column(String(30), default="unverified", server_default="unverified", nullable=False)
    classification_confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    classification_source: Mapped[str | None] = mapped_column(String(120))
    extra_data: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

class Asset(UUIDPrimaryKey, Base):
    __tablename__ = "assets"
    __table_args__ = (UniqueConstraint("sha256", name="uq_assets_sha256"), CheckConstraint("file_size_bytes IS NULL OR file_size_bytes >= 0", name="ck_assets_file_size_nonnegative"))
    asset_type: Mapped[str] = mapped_column(String(40), nullable=False)
    storage_provider: Mapped[str | None] = mapped_column(String(40))
    storage_key: Mapped[str | None] = mapped_column(Text)
    public_url: Mapped[str | None] = mapped_column(Text)
    mime_type: Mapped[str | None] = mapped_column(String(120))
    file_size_bytes: Mapped[int | None] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    extra_data: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class LandingPage(UUIDPrimaryKey, Base):
    __tablename__ = "landing_pages"
    __table_args__ = (Index("ix_landing_pages_normalized_final_url", "normalized_final_url"),)
    offer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("native_hunter.offers.id", ondelete="SET NULL"), index=True)
    original_url: Mapped[str] = mapped_column(Text, nullable=False)
    final_url: Mapped[str | None] = mapped_column(Text)
    normalized_final_url: Mapped[str | None] = mapped_column(Text)
    domain: Mapped[str | None] = mapped_column(String(255), index=True)
    http_status: Mapped[int | None] = mapped_column(Integer)
    content_type: Mapped[str | None] = mapped_column(String(120))
    first_captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    latest_content_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    latest_text_asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("native_hunter.assets.id", ondelete="SET NULL"))
    inspection_status: Mapped[str] = mapped_column(String(30), default="pending", server_default="pending", nullable=False)
    extra_data: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

class Ad(UUIDPrimaryKey, Base):
    __tablename__ = "ads"
    advertiser_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("native_hunter.advertisers.id", ondelete="SET NULL"), index=True)
    offer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("native_hunter.offers.id", ondelete="SET NULL"), index=True)
    network_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("native_hunter.ad_networks.id", ondelete="SET NULL"), index=True)
    external_id: Mapped[str | None] = mapped_column(String(255), index=True)
    status: Mapped[str] = mapped_column(String(30), default="active", server_default="active", nullable=False)
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    extra_data: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    creatives: Mapped[list[AdCreative]] = relationship(
        secondary=lambda: Base.metadata.tables["native_hunter.ad_creative_assignments"],
        passive_deletes=True,
    )

class AdCreative(UUIDPrimaryKey, Base):
    __tablename__ = "ad_creatives"
    __table_args__ = (UniqueConstraint("fingerprint", name="uq_ad_creatives_fingerprint"),)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    call_to_action: Mapped[str | None] = mapped_column(String(200))
    image_asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("native_hunter.assets.id", ondelete="SET NULL"))
    format: Mapped[str | None] = mapped_column(String(40))
    language: Mapped[str | None] = mapped_column(String(12))
    device_hint: Mapped[str | None] = mapped_column(String(30))
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class AdCreativeAssignment(Base):
    __tablename__ = "ad_creative_assignments"
    __table_args__ = (UniqueConstraint("ad_id", "creative_id", name="uq_ad_creative_assignments_pair"),)
    ad_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("native_hunter.ads.id", ondelete="RESTRICT"), primary_key=True)
    creative_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("native_hunter.ad_creatives.id", ondelete="RESTRICT"), primary_key=True)
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class CaptureJob(UUIDPrimaryKey, Base):
    __tablename__ = "capture_jobs"
    publisher_page_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("native_hunter.publisher_pages.id", ondelete="RESTRICT"), nullable=False, index=True)
    job_type: Mapped[str] = mapped_column(String(40), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=2, server_default="2", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="queued", server_default="queued", nullable=False, index=True)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, server_default="3", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

class CaptureRun(UUIDPrimaryKey, Base):
    __tablename__ = "capture_runs"
    capture_job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("native_hunter.capture_jobs.id", ondelete="SET NULL"), index=True)
    publisher_page_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("native_hunter.publisher_pages.id", ondelete="SET NULL"), index=True)
    landing_page_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("native_hunter.landing_pages.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    worker_name: Mapped[str | None] = mapped_column(String(120))
    error_code: Mapped[str | None] = mapped_column(String(80))
    error_message: Mapped[str | None] = mapped_column(Text)
    pages_checked: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    ads_detected: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    result_metadata: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class AdObservation(UUIDPrimaryKey, Base):
    __tablename__ = "ad_observations"
    __table_args__ = (Index("ix_ad_observations_publisher_observed", "publisher_id", "observed_at"), Index("ix_ad_observations_creative_observed", "creative_id", "observed_at"))
    ad_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("native_hunter.ads.id", ondelete="RESTRICT"), nullable=False, index=True)
    creative_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("native_hunter.ad_creatives.id", ondelete="RESTRICT"), nullable=False, index=True)
    publisher_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("native_hunter.publishers.id", ondelete="RESTRICT"), nullable=False, index=True)
    publisher_page_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("native_hunter.publisher_pages.id", ondelete="SET NULL"))
    network_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("native_hunter.ad_networks.id", ondelete="SET NULL"))
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    device_type: Mapped[str | None] = mapped_column(String(30))
    viewport_width: Mapped[int | None] = mapped_column(Integer)
    viewport_height: Mapped[int | None] = mapped_column(Integer)
    placement_label: Mapped[str | None] = mapped_column(String(200))
    position_hint: Mapped[str | None] = mapped_column(String(120))
    landing_page_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("native_hunter.landing_pages.id", ondelete="SET NULL"), index=True)
    capture_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("native_hunter.capture_runs.id", ondelete="SET NULL"), index=True)
    evidence_asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("native_hunter.assets.id", ondelete="SET NULL"))
    detection_method: Mapped[str | None] = mapped_column(String(80))
    detection_confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    raw_metadata: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class RedirectEvent(UUIDPrimaryKey, Base):
    __tablename__ = "redirect_events"
    __table_args__ = (UniqueConstraint("capture_run_id", "sequence_number", name="uq_redirect_events_run_sequence"),)
    landing_page_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("native_hunter.landing_pages.id", ondelete="RESTRICT"), nullable=False, index=True)
    capture_run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("native_hunter.capture_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    destination_url: Mapped[str] = mapped_column(Text, nullable=False)
    http_status: Mapped[int | None] = mapped_column(Integer)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

class AgentLog(UUIDPrimaryKey, Base):
    __tablename__ = "agent_logs"
    __table_args__ = (Index("ix_agent_logs_run_created", "capture_run_id", "created_at"),)
    capture_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("native_hunter.capture_runs.id", ondelete="SET NULL"), index=True)
    agent_name: Mapped[str] = mapped_column(String(120), nullable=False)
    level: Mapped[str] = mapped_column(String(20), nullable=False)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    context: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
