from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    JSON,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


# Portable JSON type: JSONB on PostgreSQL, JSON on SQLite
PortableJSON = JSON().with_variant(JSONB(), "postgresql")
# Portable BIGINT PK: Identity BIGINT on PostgreSQL, INTEGER autoincrement on SQLite
BigIntPK = BigInteger().with_variant(Integer(), "sqlite")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class RawOverturePlace(Base):
    """Separate raw table for Overture Maps Places (CDLA-Permissive-2.0)."""

    __tablename__ = "raw_overture_places"
    __table_args__ = (
        Index("raw_overture_places_city_cat_idx", "city", "primary_category"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, Identity(), primary_key=True)
    overture_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    release_version: Mapped[str] = mapped_column(Text, nullable=False)
    license_name: Mapped[str] = mapped_column(
        Text, nullable=False, default="CDLA-Permissive-2.0"
    )
    license_url: Mapped[str] = mapped_column(
        Text, nullable=False, default="https://cdla.dev/permissive-2-0/"
    )
    attribution_text: Mapped[str] = mapped_column(
        Text, nullable=False, default="Overture Maps Foundation"
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    primary_category: Mapped[str | None] = mapped_column(Text, nullable=True)
    basic_category: Mapped[str | None] = mapped_column(Text, nullable=True)
    taxonomy_hierarchy: Mapped[list[Any]] = mapped_column(
        PortableJSON, nullable=False, default=list
    )
    alternate_categories: Mapped[list[Any]] = mapped_column(
        PortableJSON, nullable=False, default=list
    )
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    operating_status: Mapped[str | None] = mapped_column(Text, nullable=True)
    address_freeform: Mapped[str | None] = mapped_column(Text, nullable=True)
    locality: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[str | None] = mapped_column(Text, nullable=True)
    postcode: Mapped[str | None] = mapped_column(Text, nullable=True)
    country: Mapped[str] = mapped_column(Text, nullable=False, default="IN")
    phones: Mapped[list[Any]] = mapped_column(PortableJSON, nullable=False, default=list)
    websites: Mapped[list[Any]] = mapped_column(PortableJSON, nullable=False, default=list)
    socials: Mapped[list[Any]] = mapped_column(PortableJSON, nullable=False, default=list)
    emails: Mapped[list[Any]] = mapped_column(PortableJSON, nullable=False, default=list)
    sources: Mapped[list[Any]] = mapped_column(PortableJSON, nullable=False, default=list)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON, nullable=False, default=dict
    )
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    last_checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class RawOsmPlace(Base):
    """Separate raw table for OpenStreetMap Places (ODbL-1.0 attribution)."""

    __tablename__ = "raw_osm_places"
    __table_args__ = (
        UniqueConstraint("osm_type", "osm_id", name="uq_raw_osm_type_id"),
        CheckConstraint("osm_type IN ('node', 'way', 'relation')", name="ck_raw_osm_type"),
        Index("raw_osm_places_city_cat_idx", "city", "mapped_category"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, Identity(), primary_key=True)
    osm_type: Mapped[str] = mapped_column(Text, nullable=False)
    osm_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    license_name: Mapped[str] = mapped_column(Text, nullable=False, default="ODbL-1.0")
    license_url: Mapped[str] = mapped_column(
        Text, nullable=False, default="https://opendatacommons.org/licenses/odbl/1-0/"
    )
    attribution_text: Mapped[str] = mapped_column(
        Text, nullable=False, default="© OpenStreetMap contributors"
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    osm_category_tag: Mapped[str | None] = mapped_column(Text, nullable=True)
    mapped_category: Mapped[str | None] = mapped_column(Text, nullable=True)
    address_freeform: Mapped[str | None] = mapped_column(Text, nullable=True)
    locality: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[str | None] = mapped_column(Text, nullable=True)
    postcode: Mapped[str | None] = mapped_column(Text, nullable=True)
    phones: Mapped[list[Any]] = mapped_column(PortableJSON, nullable=False, default=list)
    whatsapp_raw: Mapped[str | None] = mapped_column(Text, nullable=True)
    websites: Mapped[list[Any]] = mapped_column(PortableJSON, nullable=False, default=list)
    emails: Mapped[list[Any]] = mapped_column(PortableJSON, nullable=False, default=list)
    tags: Mapped[dict[str, Any]] = mapped_column(PortableJSON, nullable=False, default=dict)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    osm_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    last_checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    @property
    def osm_composite_id(self) -> str:
        return f"{self.osm_type}/{self.osm_id}"


class RawFoursquarePlace(Base):
    """Separate raw table for Foursquare Open Source Places (Apache-2.0)."""

    __tablename__ = "raw_foursquare_places"
    __table_args__ = (
        Index("raw_foursquare_places_city_cat_idx", "city", "mapped_category"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, Identity(), primary_key=True)
    fsq_place_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    release_date: Mapped[str] = mapped_column(Text, nullable=False)
    license_name: Mapped[str] = mapped_column(Text, nullable=False, default="Apache-2.0")
    license_url: Mapped[str] = mapped_column(
        Text, nullable=False, default="https://www.apache.org/licenses/LICENSE-2.0"
    )
    attribution_text: Mapped[str] = mapped_column(
        Text, nullable=False, default="Foursquare Open Source Places"
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    fsq_category_labels: Mapped[list[Any]] = mapped_column(
        PortableJSON, nullable=False, default=list
    )
    mapped_category: Mapped[str | None] = mapped_column(Text, nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    locality: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[str | None] = mapped_column(Text, nullable=True)
    postcode: Mapped[str | None] = mapped_column(Text, nullable=True)
    country: Mapped[str] = mapped_column(Text, nullable=False, default="IN")
    tel: Mapped[str | None] = mapped_column(Text, nullable=True)
    website: Mapped[str | None] = mapped_column(Text, nullable=True)
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    date_refreshed: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON, nullable=False, default=dict
    )
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    last_checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class Business(Base):
    """Normalized, provider-independent business directory table."""

    __tablename__ = "businesses"
    __table_args__ = (
        Index("businesses_city_cat_idx", "city", "category"),
        Index("businesses_locality_idx", "locality"),
        Index("businesses_state_pin_idx", "state", "pin_code"),
        Index("businesses_phone_idx", "phone_e164"),
        Index("businesses_domain_idx", "website_domain"),
        Index("businesses_suppressed_idx", "is_suppressed"),
        Index("businesses_verified_idx", "last_verified_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, Identity(), primary_key=True)
    business_name: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_name: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    sub_category: Mapped[str | None] = mapped_column(Text, nullable=True)
    complete_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    locality: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False)
    pin_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    country: Mapped[str] = mapped_column(Text, nullable=False, default="IN")
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Phone (business-only, stored as text to preserve +91)
    phone_e164: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone_source: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone_source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone_last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # WhatsApp (business-only, genuine listed wa.me / OSM contact:whatsapp)
    whatsapp_e164: Mapped[str | None] = mapped_column(Text, nullable=True)
    whatsapp_source: Mapped[str | None] = mapped_column(Text, nullable=True)
    whatsapp_source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    whatsapp_last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Email
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    email_source: Mapped[str | None] = mapped_column(Text, nullable=True)
    email_source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    email_last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Website
    website_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    website_domain: Mapped[str | None] = mapped_column(Text, nullable=True)
    website_source: Mapped[str | None] = mapped_column(Text, nullable=True)
    website_source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    website_last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Provenance & License Tracking
    primary_source: Mapped[str] = mapped_column(Text, nullable=False)
    source_license: Mapped[str] = mapped_column(Text, nullable=False)
    attribution_text: Mapped[str] = mapped_column(Text, nullable=False)
    contains_osm_odbl: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    overture_record_id: Mapped[int | None] = mapped_column(
        BigIntPK, ForeignKey("raw_overture_places.id", ondelete="SET NULL"), nullable=True
    )
    osm_record_id: Mapped[int | None] = mapped_column(
        BigIntPK, ForeignKey("raw_osm_places.id", ondelete="SET NULL"), nullable=True
    )
    foursquare_record_id: Mapped[int | None] = mapped_column(
        BigIntPK, ForeignKey("raw_foursquare_places.id", ondelete="SET NULL"), nullable=True
    )
    source_refs: Mapped[list[Any]] = mapped_column(PortableJSON, nullable=False, default=list)

    # Strictly nullable placeholder for future licensed Google Places API adapter ONLY
    google_place_id: Mapped[str | None] = mapped_column(Text, nullable=True, unique=True)

    # Verification & Licensed-Only Ratings
    is_contact_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    licensed_rating: Mapped[float | None] = mapped_column(Float, nullable=True)
    licensed_review_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    licensed_rating_source: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Compliance & Timestamps
    is_suppressed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    suppressed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class RemovalRequest(Base):
    """Public opt-out / removal request submissions."""

    __tablename__ = "removal_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('received', 'verified_suppressed', 'rejected')",
            name="ck_removal_requests_status",
        ),
        Index("removal_requests_status_idx", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, Identity(), primary_key=True)
    business_id: Mapped[int | None] = mapped_column(
        BigIntPK, ForeignKey("businesses.id", ondelete="SET NULL"), nullable=True
    )
    business_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone_e164: Mapped[str | None] = mapped_column(Text, nullable=True)
    website_domain: Mapped[str | None] = mapped_column(Text, nullable=True)
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    requester_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    requester_email: Mapped[str | None] = mapped_column(Text, nullable=True)
    requester_role: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="received")
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class SuppressionEntry(Base):
    """Suppression list checked on every ingest, search, and export."""

    __tablename__ = "suppression_list"
    __table_args__ = (
        UniqueConstraint("match_type", "match_value", name="uq_suppression_type_value"),
        CheckConstraint(
            "match_type IN ('phone', 'whatsapp', 'email', 'website_domain', "
            "'source_id', 'business_name_city', 'business_id')",
            name="ck_suppression_match_type",
        ),
        Index("suppression_active_lookup_idx", "match_type", "match_value", "is_active"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, Identity(), primary_key=True)
    match_type: Mapped[str] = mapped_column(Text, nullable=False)
    match_value: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    requested_by: Mapped[str | None] = mapped_column(Text, nullable=True)
    removal_request_id: Mapped[int | None] = mapped_column(
        BigIntPK, ForeignKey("removal_requests.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class Workspace(Base):
    """Multi-tenant SaaS workspace holding plan tier and monthly credit allowance."""

    __tablename__ = "workspaces"

    id: Mapped[int] = mapped_column(BigIntPK, Identity(), primary_key=True)
    slug: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    clerk_org_id: Mapped[str | None] = mapped_column(Text, nullable=True, unique=True)
    plan_tier: Mapped[str] = mapped_column(Text, nullable=False, default="free")
    monthly_credit_allowance: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class WorkspaceMember(Base):
    """Membership linking Clerk user IDs to workspaces."""

    __tablename__ = "workspace_members"
    __table_args__ = (
        UniqueConstraint("workspace_id", "clerk_user_id", name="uq_workspace_member"),
        CheckConstraint("role IN ('owner', 'admin', 'member')", name="ck_workspace_member_role"),
        Index("workspace_members_user_idx", "clerk_user_id"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, Identity(), primary_key=True)
    workspace_id: Mapped[int] = mapped_column(
        BigIntPK, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    clerk_user_id: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    role: Mapped[str] = mapped_column(Text, nullable=False, default="member")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class ExportLog(Base):
    """Audit log for every XLSX / CSV export (workspace-scoped)."""

    __tablename__ = "export_logs"
    __table_args__ = (
        CheckConstraint("export_format IN ('xlsx', 'csv')", name="ck_export_logs_format"),
        Index("export_logs_created_at_idx", "created_at"),
        Index("export_logs_workspace_created_idx", "workspace_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, Identity(), primary_key=True)
    workspace_id: Mapped[int | None] = mapped_column(
        BigIntPK, ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    export_format: Mapped[str] = mapped_column(Text, nullable=False)
    requested_by: Mapped[str] = mapped_column(Text, nullable=False, default="anonymous")
    filters_applied: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON, nullable=False, default=dict
    )
    sort_by: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[str | None] = mapped_column(Text, nullable=True)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    suppressed_excluded_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    included_sources: Mapped[list[Any]] = mapped_column(
        PortableJSON, nullable=False, default=list
    )
    file_sha256: Mapped[str] = mapped_column(Text, nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class CreditLedgerEntry(Base):
    """Immutable append-only credit ledger for workspace export metering."""

    __tablename__ = "credit_ledger"
    __table_args__ = (
        CheckConstraint("delta <> 0", name="ck_credit_ledger_delta_nonzero"),
        CheckConstraint(
            "entry_type IN ('monthly_grant', 'export_deduction', 'manual_adjustment', 'refund')",
            name="ck_credit_ledger_type",
        ),
        Index("credit_ledger_workspace_created_idx", "workspace_id", "created_at"),
        Index("credit_ledger_workspace_period_idx", "workspace_id", "billing_period", "entry_type"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, Identity(), primary_key=True)
    workspace_id: Mapped[int] = mapped_column(
        BigIntPK, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    delta: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    entry_type: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    export_log_id: Mapped[int | None] = mapped_column(
        BigIntPK, ForeignKey("export_logs.id", ondelete="SET NULL"), nullable=True
    )
    actor_user_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    billing_period: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class BackgroundJob(Base):
    """Postgres-native job queue table (FOR UPDATE SKIP LOCKED)."""

    __tablename__ = "background_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed', 'dead')",
            name="ck_background_jobs_status",
        ),
        Index(
            "background_jobs_poll_idx",
            "queue_name",
            "status",
            "priority",
            "run_after",
            "id",
        ),
    )

    id: Mapped[int] = mapped_column(BigIntPK, Identity(), primary_key=True)
    queue_name: Mapped[str] = mapped_column(Text, nullable=False, default="default")
    job_type: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON, nullable=False, default=dict
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending")
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    run_after: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    locked_by: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow, server_default=text("CURRENT_TIMESTAMP")
    )
