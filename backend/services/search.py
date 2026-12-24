import math

from sqlalchemy import Select, case, func, or_, select, text
from sqlalchemy.orm import Session

from backend.db.models import Business
from backend.db.session import is_postgres
from backend.models.schemas import BusinessFilterParams
from backend.services.normalization import haversine_meters
from backend.services.suppression import SuppressionService


def _build_base_query(
    session: Session,
    params: BusinessFilterParams,
) -> Select[tuple[Business]]:
    stmt: Select[tuple[Business]] = select(Business).where(Business.is_suppressed.is_(False))

    if params.category:
        stmt = stmt.where(func.lower(Business.category) == params.category.strip().lower())
    if params.state:
        stmt = stmt.where(func.lower(Business.state) == params.state.strip().lower())
    if params.city:
        stmt = stmt.where(func.lower(Business.city) == params.city.strip().lower())
    if params.locality:
        loc_pattern = f"%{params.locality.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(func.coalesce(Business.locality, "")).like(loc_pattern),
                func.lower(func.coalesce(Business.complete_address, "")).like(loc_pattern),
            )
        )
    if params.pin_code:
        stmt = stmt.where(Business.pin_code == params.pin_code.strip())

    if params.q:
        q_pattern = f"%{params.q.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Business.business_name).like(q_pattern),
                func.lower(func.coalesce(Business.complete_address, "")).like(q_pattern),
                func.lower(func.coalesce(Business.locality, "")).like(q_pattern),
                func.lower(func.coalesce(Business.sub_category, "")).like(q_pattern),
            )
        )

    # Contact availability filters
    if params.website == "found":
        stmt = stmt.where(Business.website_url.is_not(None), Business.website_url != "")
    elif params.website == "none":
        stmt = stmt.where(or_(Business.website_url.is_(None), Business.website_url == ""))

    if params.phone == "found":
        stmt = stmt.where(Business.phone_e164.is_not(None), Business.phone_e164 != "")
    elif params.phone == "none":
        stmt = stmt.where(or_(Business.phone_e164.is_(None), Business.phone_e164 == ""))

    if params.whatsapp == "found":
        stmt = stmt.where(Business.whatsapp_e164.is_not(None), Business.whatsapp_e164 != "")
    elif params.whatsapp == "none":
        stmt = stmt.where(or_(Business.whatsapp_e164.is_(None), Business.whatsapp_e164 == ""))

    if params.verified_only:
        stmt = stmt.where(Business.is_contact_verified.is_(True))

    if params.exclude_odbl:
        stmt = stmt.where(Business.contains_osm_odbl.is_(False))

    # Geographic radius filter
    postgres = is_postgres(session.get_bind())
    if params.lat is not None and params.lon is not None and params.radius_km is not None:
        radius_meters = params.radius_km * 1000.0
        if postgres:
            stmt = stmt.where(
                text(
                    "geom IS NOT NULL AND ST_DWithin("
                    "geom, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, :radius_m)"
                ).bindparams(lon=params.lon, lat=params.lat, radius_m=radius_meters)
            )
        else:
            # Bounding-box pre-filter for SQLite; exact Haversine applied below
            lat_delta = params.radius_km / 111.0
            cos_lat = max(0.01, math.cos(math.radians(params.lat)))
            lon_delta = params.radius_km / (111.0 * cos_lat)
            stmt = stmt.where(
                Business.latitude.is_not(None),
                Business.longitude.is_not(None),
                Business.latitude.between(params.lat - lat_delta, params.lat + lat_delta),
                Business.longitude.between(params.lon - lon_delta, params.lon + lon_delta),
            )

    return stmt


def _apply_sorting(
    stmt: Select[tuple[Business]],
    params: BusinessFilterParams,
) -> Select[tuple[Business]]:
    desc = params.sort_order == "desc"

    def _dir(expr):
        return expr.desc() if desc else expr.asc()

    def _dir_nulls_last(expr):
        return expr.desc().nullslast() if desc else expr.asc().nullslast()

    if params.sort_by == "business_name":
        return stmt.order_by(_dir(func.lower(Business.business_name)), Business.id.asc())
    if params.sort_by == "location":
        return stmt.order_by(
            _dir(func.lower(Business.state)),
            _dir(func.lower(Business.city)),
            _dir_nulls_last(func.lower(Business.locality)),
            func.lower(Business.business_name).asc(),
        )
    if params.sort_by == "category":
        return stmt.order_by(
            _dir(func.lower(Business.category)),
            _dir_nulls_last(func.lower(Business.sub_category)),
            func.lower(Business.business_name).asc(),
        )
    if params.sort_by == "website_availability":
        has_website = case((Business.website_url.is_not(None), 1), else_=0)
        return stmt.order_by(_dir(has_website), func.lower(Business.business_name).asc())
    if params.sort_by == "last_verified_date":
        return stmt.order_by(
            _dir_nulls_last(Business.last_verified_at),
            func.lower(Business.business_name).asc(),
        )
    if params.sort_by == "rating":
        return stmt.order_by(
            _dir_nulls_last(Business.licensed_rating),
            func.lower(Business.business_name).asc(),
        )
    if params.sort_by == "reviews":
        return stmt.order_by(
            _dir_nulls_last(Business.licensed_review_count),
            func.lower(Business.business_name).asc(),
        )

    return stmt.order_by(func.lower(Business.business_name).asc(), Business.id.asc())


def query_businesses(
    session: Session,
    params: BusinessFilterParams,
    *,
    paginate: bool = True,
    max_rows: int | None = None,
) -> tuple[list[Business], int, int]:
    """Execute DB-level filter & sort query with defense-in-depth suppression check.

    Returns (items, total_matching, suppressed_excluded_count).
    """
    stmt = _apply_sorting(_build_base_query(session, params), params)
    rows = list(session.execute(stmt).scalars().all())

    # Exact Haversine check on non-PostGIS backends
    if (
        not is_postgres(session.get_bind())
        and params.lat is not None
        and params.lon is not None
        and params.radius_km is not None
    ):
        radius_m = params.radius_km * 1000.0
        filtered_geo: list[Business] = []
        for biz in rows:
            dist = haversine_meters(params.lat, params.lon, biz.latitude, biz.longitude)
            if dist is not None and dist <= radius_m:
                filtered_geo.append(biz)
        rows = filtered_geo

    # Defense-in-depth: check active suppression_list rules even if flag wasn't synced yet
    rules = SuppressionService.get_active_rule_sets(session)
    active_rows: list[Business] = []
    suppressed_excluded = 0

    for biz in rows:
        if rules.matches_business(biz):
            suppressed_excluded += 1
            continue
        active_rows.append(biz)

    # Also count DB-flagged suppressed rows matching the non-suppression filters for audit visibility
    if not paginate:
        suppressed_flagged_count = _count_flagged_suppressed(session, params)
        suppressed_excluded += suppressed_flagged_count

    total = len(active_rows)
    if max_rows is not None:
        active_rows = active_rows[:max_rows]
    elif paginate:
        start = (params.page - 1) * params.page_size
        end = start + params.page_size
        active_rows = active_rows[start:end]

    return active_rows, total, suppressed_excluded


def _count_flagged_suppressed(session: Session, params: BusinessFilterParams) -> int:
    """Count rows already flagged is_suppressed=TRUE in this city/category scope for audit logs."""
    stmt = select(func.count(Business.id)).where(Business.is_suppressed.is_(True))
    if params.category:
        stmt = stmt.where(func.lower(Business.category) == params.category.strip().lower())
    if params.city:
        stmt = stmt.where(func.lower(Business.city) == params.city.strip().lower())
    if params.state:
        stmt = stmt.where(func.lower(Business.state) == params.state.strip().lower())
    if params.locality:
        loc_pattern = f"%{params.locality.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(func.coalesce(Business.locality, "")).like(loc_pattern),
                func.lower(func.coalesce(Business.complete_address, "")).like(loc_pattern),
            )
        )
    return int(session.execute(stmt).scalar_one() or 0)
