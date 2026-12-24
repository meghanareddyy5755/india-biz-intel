from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from backend.adapters.locations import RegionConfig


class CanonicalPlace(BaseModel):
    """Provider-independent place payload emitted by every source adapter."""

    source_name: str  # e.g. "overture_maps", "osm"
    source_record_id: str  # e.g. Overture GERS UUID or "node/123456"
    source_url: str | None = None
    license_name: str
    license_url: str
    attribution_text: str
    is_odbl: bool = False

    # Core identity & taxonomy
    name: str
    canonical_category: str  # e.g. "cafe", "gym"
    raw_category: str | None = None
    basic_category: str | None = None
    taxonomy_hierarchy: list[str] = Field(default_factory=list)
    alternate_categories: list[str] = Field(default_factory=list)
    confidence: float | None = None
    operating_status: str | None = None

    # Location & address
    address_freeform: str | None = None
    locality: str | None = None
    city: str
    state: str
    postcode: str | None = None
    country: str = "IN"
    latitude: float | None = None
    longitude: float | None = None

    # Business-only raw contact lists
    phones: list[str] = Field(default_factory=list)
    whatsapp_raw: str | None = None
    websites: list[str] = Field(default_factory=list)
    socials: list[str] = Field(default_factory=list)
    emails: list[str] = Field(default_factory=list)

    # Extra source metadata
    release_version: str | None = None
    source_datasets: list[dict[str, Any]] = Field(default_factory=list)
    source_timestamp: datetime | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)
    checked_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SourceAdapter(ABC):
    """Contract for open-data and future licensed commercial data adapters."""

    source_name: str
    license_name: str

    @abstractmethod
    def fetch(self, region: RegionConfig, categories: list[str]) -> list[CanonicalPlace]:
        """Fetch places inside `region` matching canonical `categories`."""
        raise NotImplementedError
