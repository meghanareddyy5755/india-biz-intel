from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables / .env."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Database
    database_url: str = Field(
        default="sqlite:///./data/india_biz_intel.db",
        description="SQLAlchemy DB URL (PostgreSQL+PostGIS primary, SQLite zero-setup fallback)",
    )

    # Overture Maps (DuckDB S3)
    overture_release: str = Field(default="latest")
    overture_s3_bucket: str = Field(default="s3://overturemaps-us-west-2")
    overture_s3_region: str = Field(default="us-west-2")
    overture_stac_catalog_url: str = Field(default="https://stac.overturemaps.org/catalog.json")
    overture_fallback_release: str = Field(default="2026-12-16.0")
    overture_local_parquet_path: str = Field(default="data/india_overture_places.parquet")

    # Foursquare OS Places (Optional — Apache-2.0, requires free HF_TOKEN)
    hf_token: str = Field(default="")
    foursquare_release_date: str = Field(default="2026-12-17")
    foursquare_parquet_glob: str = Field(
        default="hf://datasets/foursquare/fsq-os-places/release/dt={release_date}/places/parquet/*.parquet"
    )

    # OpenStreetMap Overpass API
    osm_overpass_url: str = Field(default="https://overpass-api.de/api/interpreter")
    osm_overpass_fallback_url: str = Field(default="https://overpass.kumi.systems/api/interpreter")
    osm_user_agent: str = Field(
        default="IndiaBizIntel/0.1 (compliance-first open data directory)"
    )
    osm_request_timeout_seconds: int = Field(default=90, ge=10, le=300)

    # Defaults
    default_city: str = Field(default="hyderabad")
    default_state: str = Field(default="Telangana")
    default_categories: str = Field(default="cafe,gym")

    # AI (Phase 3)
    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-2.5-flash")

    # CORS (Phase 3 frontend)
    cors_origins: str = Field(default="http://localhost:3000,http://127.0.0.1:3000")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    # Website Enrichment Worker (Phase 2 — robots.txt compliant)
    enrichment_user_agent: str = Field(
        default="IndiaBizIntelBot/0.2 (compliance-first open business directory)"
    )
    enrichment_min_delay_seconds: float = Field(default=1.5, ge=0.0, le=60.0)
    enrichment_max_crawl_delay_seconds: float = Field(default=15.0, ge=1.0, le=120.0)
    enrichment_connect_timeout_seconds: float = Field(default=5.0, ge=1.0, le=30.0)
    enrichment_read_timeout_seconds: float = Field(default=10.0, ge=1.0, le=60.0)
    enrichment_max_bytes: int = Field(default=1_500_000, ge=50_000, le=10_000_000)
    enrichment_max_contact_pages: int = Field(default=2, ge=0, le=5)
    enrichment_max_retries: int = Field(default=2, ge=0, le=5)

    # Auth & Multi-Tenant SaaS Credits (Phase 4)
    auth_mode: Literal["dev_bypass", "clerk"] = Field(default="dev_bypass")
    clerk_jwks_url: str = Field(default="")
    clerk_issuer: str = Field(default="")
    clerk_audience: str = Field(default="")
    default_free_monthly_credits: int = Field(default=100, ge=0)
    export_rows_per_credit: int = Field(default=100, ge=1)

    # App
    app_env: Literal["development", "staging", "production", "test"] = Field(
        default="development"
    )
    log_level: str = Field(default="INFO")
    max_export_rows: int = Field(default=50000, ge=1, le=200000)

    @property
    def default_category_list(self) -> list[str]:
        return [c.strip().lower() for c in self.default_categories.split(",") if c.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
