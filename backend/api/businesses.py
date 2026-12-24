from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.adapters.locations import ALL_INDIAN_STATE_NAMES
from backend.db.models import Business
from backend.db.session import get_db
from backend.models.schemas import (
    AvailabilityFilter,
    BusinessFilterParams,
    BusinessListResponse,
    BusinessOut,
    SortField,
    SortOrder,
)
from backend.services.search import query_businesses
from backend.services.suppression import SuppressionService

router = APIRouter(prefix="/api/v1/businesses", tags=["Businesses"])


@router.get("/meta")
def get_directory_meta(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return live directory counts and filter facets from active non-suppressed records."""
    base = Business.is_suppressed.is_(False)

    total = int(db.execute(select(func.count(Business.id)).where(base)).scalar_one() or 0)
    with_phone = int(
        db.execute(
            select(func.count(Business.id)).where(
                base, Business.phone_e164.is_not(None), Business.phone_e164 != ""
            )
        ).scalar_one()
        or 0
    )
    with_website = int(
        db.execute(
            select(func.count(Business.id)).where(
                base, Business.website_url.is_not(None), Business.website_url != ""
            )
        ).scalar_one()
        or 0
    )
    with_whatsapp = int(
        db.execute(
            select(func.count(Business.id)).where(
                base, Business.whatsapp_e164.is_not(None), Business.whatsapp_e164 != ""
            )
        ).scalar_one()
        or 0
    )
    verified_count = int(
        db.execute(
            select(func.count(Business.id)).where(base, Business.is_contact_verified.is_(True))
        ).scalar_one()
        or 0
    )

    states = [
        str(r)
        for r in db.execute(
            select(Business.state).where(base).distinct().order_by(Business.state.asc())
        ).scalars().all()
        if r
    ]
    cities = [
        str(r)
        for r in db.execute(
            select(Business.city).where(base).distinct().order_by(Business.city.asc())
        ).scalars().all()
        if r
    ]
    categories = [
        str(r)
        for r in db.execute(
            select(Business.category).where(base).distinct().order_by(Business.category.asc())
        ).scalars().all()
        if r
    ]
    locality_rows = db.execute(
        select(Business.locality, func.count(Business.id).label("cnt"))
        .where(base, Business.locality.is_not(None), Business.locality != "")
        .group_by(Business.locality)
        .order_by(func.count(Business.id).desc())
        .limit(40)
    ).all()

    return {
        "total_businesses": total,
        "with_phone": with_phone,
        "with_website": with_website,
        "with_whatsapp": with_whatsapp,
        "verified_count": verified_count,
        "states": states,
        "all_indian_states": ALL_INDIAN_STATE_NAMES,
        "cities": cities,
        "categories": categories,
        "localities": [{"name": str(loc), "count": int(cnt)} for loc, cnt in locality_rows],
    }


def parse_filter_params(
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    state: str | None = Query(default=None),
    city: str | None = Query(default=None),
    locality: str | None = Query(default=None),
    pin_code: str | None = Query(default=None),
    lat: float | None = Query(default=None, ge=-90, le=90),
    lon: float | None = Query(default=None, ge=-180, le=180),
    radius_km: float | None = Query(default=None, gt=0, le=200),
    website: AvailabilityFilter = Query(default="all"),
    phone: AvailabilityFilter = Query(default="all"),
    whatsapp: AvailabilityFilter = Query(default="all"),
    verified_only: bool = Query(default=False),
    exclude_odbl: bool = Query(default=False),
    sort_by: SortField = Query(default="business_name"),
    sort_order: SortOrder = Query(default="asc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
) -> BusinessFilterParams:
    try:
        return BusinessFilterParams(
            q=q,
            category=category,
            state=state,
            city=city,
            locality=locality,
            pin_code=pin_code,
            lat=lat,
            lon=lon,
            radius_km=radius_km,
            website=website,
            phone=phone,
            whatsapp=whatsapp,
            verified_only=verified_only,
            exclude_odbl=exclude_odbl,
            sort_by=sort_by,
            sort_order=sort_order,
            page=page,
            page_size=page_size,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("", response_model=BusinessListResponse)
def list_businesses(
    filters: BusinessFilterParams = Depends(parse_filter_params),
    db: Session = Depends(get_db),
) -> BusinessListResponse:
    items, total, suppressed_excluded = query_businesses(db, filters, paginate=True)
    return BusinessListResponse(
        total=total,
        page=filters.page,
        page_size=filters.page_size,
        suppressed_excluded_count=suppressed_excluded,
        items=[BusinessOut.model_validate(b) for b in items],
    )


@router.get("/{business_id}", response_model=BusinessOut)
def get_business(
    business_id: int,
    db: Session = Depends(get_db),
) -> BusinessOut:
    biz = db.get(Business, business_id)
    if biz is None or biz.is_suppressed:
        raise HTTPException(status_code=404, detail="Business not found")

    rules = SuppressionService.get_active_rule_sets(db)
    if rules.matches_business(biz):
        raise HTTPException(status_code=404, detail="Business not found")

    return BusinessOut.model_validate(biz)
