from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from backend.adapters.locations import resolve_region
from backend.adapters.overture import OverturePlacesAdapter
from backend.db.session import get_db
from backend.services.ingestion import IngestionPipeline

router = APIRouter(prefix="/api/v1/ingest", tags=["On-Demand Ingestion"])

DEFAULT_INGEST_CATEGORIES = ["cafe", "gym", "restaurant", "clinic", "salon", "hotel"]


class OnDemandIngestRequest(BaseModel):
    state: str | None = None
    city: str | None = None
    locality: str | None = None
    categories: list[str] = Field(default_factory=lambda: list(DEFAULT_INGEST_CATEGORIES))
    limit: int = Field(default=5000, ge=1, le=10000)

    @model_validator(mode="after")
    def require_location(self) -> "OnDemandIngestRequest":
        if not any([self.state, self.city, self.locality]):
            raise ValueError("Provide at least one location field: state, city, or locality")
        return self


class OnDemandIngestResponse(BaseModel):
    location_label: str
    state: str | None = None
    city: str | None = None
    locality: str | None = None
    source_mode: str
    raw_fetched: int
    added_count: int
    duplicates_merged: int
    suppressed_excluded: int
    total_in_region: int
    by_category: dict[str, int]
    errors: list[str] = Field(default_factory=list)


@router.post("/location", response_model=OnDemandIngestResponse)
def ingest_location_on_demand(
    payload: OnDemandIngestRequest,
    db: Session = Depends(get_db),
) -> OnDemandIngestResponse:
    """Fast on-demand Overture Maps ingestion for any Indian state, city, or locality.

    Reads from `data/india_overture_places.parquet` if present locally; otherwise
    queries Overture S3 GeoParquet directly by bbox. Always enforces suppression_list
    and deduplication.
    """
    try:
        region = resolve_region(
            payload.city,
            state=payload.state,
            locality=payload.locality,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    adapter = OverturePlacesAdapter(limit=payload.limit)
    report = IngestionPipeline().run(
        db,
        region,
        payload.categories or DEFAULT_INGEST_CATEGORIES,
        [adapter],
    )

    return OnDemandIngestResponse(
        location_label=region.display_label,
        state=region.state,
        city=region.city,
        locality=region.locality,
        source_mode=adapter.last_source_mode,
        raw_fetched=report.raw_overture_ingested,
        added_count=report.added_count,
        duplicates_merged=report.duplicates_merged,
        suppressed_excluded=report.suppressed_excluded,
        total_in_region=report.total_businesses_in_region,
        by_category=report.by_category,
        errors=report.errors,
    )
