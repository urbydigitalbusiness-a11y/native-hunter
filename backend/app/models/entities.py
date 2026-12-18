from datetime import datetime
from typing import Optional

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UUIDPrimaryKey


class Publisher(UUIDPrimaryKey, Base):
    __tablename__ = "publishers"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    domain: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    country: Mapped[str] = mapped_column(String(2), default="AR", nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    pages: Mapped[list["PublisherPage"]] = relationship(back_populates="publisher")


class PublisherPage(UUIDPrimaryKey, Base):
    __tablename__ = "publisher_pages"

    publisher_id: Mapped[object] = mapped_column(
        ForeignKey("publishers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    url: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    category: Mapped[Optional[str]] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    last_visited_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    next_visit_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    publisher: Mapped["Publisher"] = relationship(back_populates="pages")


class AdNetwork(UUIDPrimaryKey, Base):
    __tablename__ = "ad_networks"

    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    website: Mapped[Optional[str]] = mapped_column(Text)


class Advertiser(UUIDPrimaryKey, Base):
    __tablename__ = "advertisers"

    name: Mapped[Optional[str]] = mapped_column(String(200))
    website: Mapped[Optional[str]] = mapped_column(Text)
    confidence: Mapped[Optional[float]] = mapped_column(Numeric(4, 3))


class Offer(UUIDPrimaryKey, Base):
    __tablename__ = "offers"

    advertiser_id: Mapped[Optional[object]] = mapped_column(
        ForeignKey("advertisers.id", ondelete="SET NULL"), index=True
    )
    name: Mapped[Optional[str]] = mapped_column(String(250))
    niche: Mapped[Optional[str]] = mapped_column(String(120), index=True)
    subniche: Mapped[Optional[str]] = mapped_column(String(120))
    product_type: Mapped[Optional[str]] = mapped_column(String(120))
    angle: Mapped[Optional[str]] = mapped_column(Text)
    promise: Mapped[Optional[str]] = mapped_column(Text)
    funnel_type: Mapped[Optional[str]] = mapped_column(String(100))


class Ad(UUIDPrimaryKey, Base):
    __tablename__ = "ads"
    __table_args__ = (
        UniqueConstraint("fingerprint", name="uq_ads_fingerprint"),
    )

    advertiser_id: Mapped[Optional[object]] = mapped_column(
        ForeignKey("advertisers.id", ondelete="SET NULL"), index=True
    )
    offer_id: Mapped[Optional[object]] = mapped_column(
        ForeignKey("offers.id", ondelete="SET NULL"), index=True
    )
    network_id: Mapped[Optional[object]] = mapped_column(
        ForeignKey("ad_networks.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[Optional[str]] = mapped_column(Text)
    description: Mapped[Optional[str]] = mapped_column(Text)
    image_url: Mapped[Optional[str]] = mapped_column(Text)
    destination_url: Mapped[Optional[str]] = mapped_column(Text)
    fingerprint: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    confidence: Mapped[Optional[float]] = mapped_column(Numeric(4, 3))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    occurrences: Mapped[list["AdOccurrence"]] = relationship(back_populates="ad")


class AdOccurrence(UUIDPrimaryKey, Base):
    __tablename__ = "ad_occurrences"

    ad_id: Mapped[object] = mapped_column(
        ForeignKey("ads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    publisher_id: Mapped[object] = mapped_column(
        ForeignKey("publishers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    publisher_page_id: Mapped[Optional[object]] = mapped_column(
        ForeignKey("publisher_pages.id", ondelete="SET NULL")
    )
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    device_type: Mapped[Optional[str]] = mapped_column(String(30))
    screenshot_url: Mapped[Optional[str]] = mapped_column(Text)
    ad: Mapped["Ad"] = relationship(back_populates="occurrences")


class LandingPage(UUIDPrimaryKey, Base):
    __tablename__ = "landing_pages"

    offer_id: Mapped[Optional[object]] = mapped_column(
        ForeignKey("offers.id", ondelete="SET NULL"), index=True
    )
    original_url: Mapped[str] = mapped_column(Text, nullable=False)
    final_url: Mapped[Optional[str]] = mapped_column(Text)
    full_screenshot_url: Mapped[Optional[str]] = mapped_column(Text)
    extracted_text: Mapped[Optional[str]] = mapped_column(Text)
    inspected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    content_hash: Mapped[Optional[str]] = mapped_column(String(64), index=True)
