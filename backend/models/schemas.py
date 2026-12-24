from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


AvailabilityFilter = Literal["all", "found", "none"]
SortField = Literal[
    "business_name",
    "location",
    "category",
    "website_availability",
    "last_verified_date",
    "rating",
    "reviews",
]
SortOrder = Literal["asc", "desc"]


class BusinessFilterParams(BaseModel):
    """Structured database-level filter and sort specification."""

    q: str | None = Field(default=None, description="Keyword search across name, address, locality")
    category: str | None = Field(default=None, description="Canonical category (e.g. cafe, gym)")
    state: str | None = Field(default=None)
    city: str | None = Field(default=None)
    locality: str | None = Field(default=None)
    pin_code: str | None = Field(default=None)

    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    radius_km: float | None = Field(default=None, gt=0, le=200)

    website: AvailabilityFilter = "all"
    phone: AvailabilityFilter = "all"
    whatsapp: AvailabilityFilter = "all"
    verified_only: bool = False
    exclude_odbl: bool = False

    sort_by: SortField = "business_name"
    sort_order: SortOrder = "asc"
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=500)

    @model_validator(mode="after")
    def validate_geo_params(self) -> "BusinessFilterParams":
        geo_vals = [self.lat, self.lon, self.radius_km]
        if any(v is not None for v in geo_vals) and not all(v is not None for v in geo_vals):
            raise ValueError("lat, lon, and radius_km must all be provided together")
        return self

    def to_filter_dict(self) -> dict[str, Any]:
        return {
            k: v
            for k, v in self.model_dump(exclude={"page", "page_size"}).items()
            if v is not None and v != "all" and v is not False
        }


class BusinessOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_name: str
    category: str
    sub_category: str | None = None
    complete_address: str | None = None
    locality: str | None = None
    city: str
    state: str
    pin_code: str | None = None
    country: str
    latitude: float | None = None
    longitude: float | None = None

    phone_e164: str | None = None
    phone_source: str | None = None
    phone_source_url: str | None = None
    phone_last_checked_at: datetime | None = None

    whatsapp_e164: str | None = None
    whatsapp_source: str | None = None
    whatsapp_source_url: str | None = None
    whatsapp_last_checked_at: datetime | None = None

    email: str | None = None
    email_source: str | None = None
    email_source_url: str | None = None
    email_last_checked_at: datetime | None = None

    website_url: str | None = None
    website_domain: str | None = None
    website_source: str | None = None
    website_source_url: str | None = None
    website_last_checked_at: datetime | None = None

    primary_source: str
    source_license: str
    attribution_text: str
    contains_osm_odbl: bool
    source_refs: list[dict[str, Any]] = Field(default_factory=list)
    google_place_id: str | None = None

    is_contact_verified: bool
    last_verified_at: datetime | None = None
    licensed_rating: float | None = None
    licensed_review_count: int | None = None
    licensed_rating_source: str | None = None

    updated_at: datetime


class BusinessListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    suppressed_excluded_count: int = 0
    items: list[BusinessOut]


class RemovalRequestCreate(BaseModel):
    business_id: int | None = None
    business_name: str | None = None
    city: str | None = None
    phone: str | None = None
    website: str | None = None
    email: str | None = None
    requester_name: str | None = None
    requester_email: str | None = None
    requester_role: str | None = None
    reason: str = Field(..., min_length=3, max_length=1000)

    @model_validator(mode="after")
    def require_identifier(self) -> "RemovalRequestCreate":
        if not any(
            [
                self.business_id,
                self.phone,
                self.website,
                self.email,
                (self.business_name and self.city),
            ]
        ):
            raise ValueError(
                "Provide at least one identifier: business_id, phone, website, email, or business_name + city"
            )
        return self


class RemovalRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int | None = None
    business_name: str | None = None
    city: str | None = None
    phone_e164: str | None = None
    website_domain: str | None = None
    email: str | None = None
    requester_name: str | None = None
    requester_email: str | None = None
    requester_role: str | None = None
    reason: str
    status: str
    processed_at: datetime | None = None
    created_at: datetime
    suppressed_businesses_count: int = 0


class SuppressionEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    match_type: str
    match_value: str
    reason: str
    requested_by: str | None = None
    removal_request_id: int | None = None
    is_active: bool
    created_at: datetime


class SuppressionEntryCreate(BaseModel):
    match_type: Literal[
        "phone",
        "whatsapp",
        "email",
        "website_domain",
        "source_id",
        "business_name_city",
        "business_id",
    ]
    match_value: str = Field(..., min_length=1, max_length=500)
    reason: str = Field(..., min_length=3, max_length=1000)
    requested_by: str | None = None


class ExportLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    workspace_id: int | None = None
    export_format: str
    requested_by: str
    filters_applied: dict[str, Any]
    sort_by: str | None = None
    sort_order: str | None = None
    row_count: int
    suppressed_excluded_count: int
    included_sources: list[str]
    file_sha256: str
    file_size_bytes: int
    created_at: datetime


class CreditLedgerEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    delta: int
    balance_after: int
    entry_type: str
    description: str
    export_log_id: int | None = None
    billing_period: str | None = None
    created_at: datetime


class WorkspaceMeOut(BaseModel):
    id: int
    slug: str
    name: str
    plan_tier: str
    monthly_credit_allowance: int
    credits_remaining: int
    billing_period: str
    auth_mode: str
    user_id: str
    role: str
    recent_ledger: list[CreditLedgerEntryOut] = Field(default_factory=list)
