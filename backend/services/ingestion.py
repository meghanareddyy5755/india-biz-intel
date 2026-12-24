import logging
from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.adapters.base import CanonicalPlace, SourceAdapter
from backend.adapters.locations import RegionConfig, is_all_categories
from backend.db.models import Business, RawFoursquarePlace, RawOsmPlace, RawOverturePlace
from backend.services.deduplication import (
    CandidateRecord,
    are_records_duplicate,
    merge_into_business,
)
from backend.services.normalization import (
    classify_state_from_pin,
    extract_first_valid_phone,
    extract_locality,
    extract_pin_code,
    extract_whatsapp_from_urls,
    normalize_email,
    normalize_indian_phone,
    normalize_name,
    normalize_website,
)
from backend.services.suppression import SuppressionService

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class DataQualityReport:
    region: str
    city: str
    state: str
    categories: list[str]
    raw_overture_ingested: int = 0
    raw_osm_ingested: int = 0
    raw_foursquare_ingested: int = 0
    raw_other_ingested: int = 0
    suppressed_excluded: int = 0
    duplicates_merged: int = 0
    added_count: int = 0
    total_businesses_in_region: int = 0
    with_phone: int = 0
    with_website: int = 0
    with_whatsapp: int = 0
    with_email: int = 0
    with_locality: int = 0
    with_pin_code: int = 0
    by_category: dict[str, int] = field(default_factory=dict)
    by_source: dict[str, int] = field(default_factory=dict)
    top_localities: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def phone_pct(self) -> float:
        return round(100.0 * self.with_phone / self.total_businesses_in_region, 1) if self.total_businesses_in_region else 0.0

    @property
    def website_pct(self) -> float:
        return round(100.0 * self.with_website / self.total_businesses_in_region, 1) if self.total_businesses_in_region else 0.0

    @property
    def whatsapp_pct(self) -> float:
        return round(100.0 * self.with_whatsapp / self.total_businesses_in_region, 1) if self.total_businesses_in_region else 0.0

    @property
    def email_pct(self) -> float:
        return round(100.0 * self.with_email / self.total_businesses_in_region, 1) if self.total_businesses_in_region else 0.0

    @property
    def locality_pct(self) -> float:
        return round(100.0 * self.with_locality / self.total_businesses_in_region, 1) if self.total_businesses_in_region else 0.0

    @property
    def pin_code_pct(self) -> float:
        return round(100.0 * self.with_pin_code / self.total_businesses_in_region, 1) if self.total_businesses_in_region else 0.0

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["percentages"] = {
            "phone_pct": self.phone_pct,
            "website_pct": self.website_pct,
            "whatsapp_pct": self.whatsapp_pct,
            "email_pct": self.email_pct,
            "locality_pct": self.locality_pct,
            "pin_code_pct": self.pin_code_pct,
        }
        return data

    def format_text(self) -> str:
        lines = [
            "=" * 68,
            f"DATA QUALITY REPORT — {self.city or self.state} ({', '.join(self.categories)})",
            "=" * 68,
            f"Raw Overture Places ingested : {self.raw_overture_ingested}",
            f"Raw OSM Places ingested      : {self.raw_osm_ingested}",
            f"Raw Foursquare OS ingested   : {self.raw_foursquare_ingested}",
        ]
        if self.raw_other_ingested:
            lines.append(f"Raw Other Adapter ingested   : {self.raw_other_ingested}")
        lines.extend(
            [
                f"New records added            : {self.added_count}",
                f"Suppressed records excluded  : {self.suppressed_excluded}",
                f"Duplicate records merged     : {self.duplicates_merged}",
                "-" * 68,
                f"Total active businesses      : {self.total_businesses_in_region}",
                f"  • With listed phone        : {self.with_phone} ({self.phone_pct}%)",
                f"  • With website             : {self.with_website} ({self.website_pct}%)",
                f"  • With WhatsApp            : {self.with_whatsapp} ({self.whatsapp_pct}%)",
                f"  • With email               : {self.with_email} ({self.email_pct}%)",
                f"  • With locality            : {self.with_locality} ({self.locality_pct}%)",
                f"  • With PIN code            : {self.with_pin_code} ({self.pin_code_pct}%)",
                "-" * 68,
                f"By category                  : {self.by_category}",
                f"By primary source            : {self.by_source}",
            ]
        )
        if self.top_localities:
            top_str = ", ".join(f"{item['locality']} ({item['count']})" for item in self.top_localities[:8])
            lines.append(f"Top localities               : {top_str}")
        if self.errors:
            lines.append("-" * 68)
            lines.append("Adapter warnings/errors:")
            for err in self.errors:
                lines.append(f"  ! {err}")
        lines.append("=" * 68)
        return "\n".join(lines)


def _upsert_raw_overture(session: Session, place: CanonicalPlace) -> int:
    existing = session.execute(
        select(RawOverturePlace).where(RawOverturePlace.overture_id == place.source_record_id)
    ).scalar_one_or_none()
    if existing is None:
        row = RawOverturePlace(
            overture_id=place.source_record_id,
            release_version=place.release_version or "unknown",
            license_name=place.license_name,
            license_url=place.license_url,
            attribution_text=place.attribution_text,
            name=place.name,
            primary_category=place.raw_category,
            basic_category=place.basic_category,
            taxonomy_hierarchy=place.taxonomy_hierarchy,
            alternate_categories=place.alternate_categories,
            confidence=place.confidence,
            operating_status=place.operating_status,
            address_freeform=place.address_freeform,
            locality=place.locality,
            city=place.city,
            state=place.state,
            postcode=place.postcode,
            country=place.country,
            phones=place.phones,
            websites=place.websites,
            socials=place.socials,
            emails=place.emails,
            sources=place.source_datasets,
            latitude=place.latitude,
            longitude=place.longitude,
            raw_payload=place.raw_payload,
            last_checked_at=place.checked_at,
        )
        session.add(row)
        session.flush()
        return int(row.id)

    existing.release_version = place.release_version or existing.release_version
    existing.name = place.name
    existing.primary_category = place.raw_category
    existing.basic_category = place.basic_category
    existing.taxonomy_hierarchy = place.taxonomy_hierarchy
    existing.alternate_categories = place.alternate_categories
    existing.confidence = place.confidence
    existing.operating_status = place.operating_status
    existing.address_freeform = place.address_freeform
    existing.locality = place.locality
    existing.city = place.city
    existing.state = place.state
    existing.postcode = place.postcode
    existing.phones = place.phones
    existing.websites = place.websites
    existing.socials = place.socials
    existing.emails = place.emails
    existing.sources = place.source_datasets
    existing.latitude = place.latitude
    existing.longitude = place.longitude
    existing.raw_payload = place.raw_payload
    existing.last_checked_at = place.checked_at
    session.flush()
    return int(existing.id)


def _upsert_raw_osm(session: Session, place: CanonicalPlace) -> int:
    osm_type, osm_id_str = place.source_record_id.split("/", 1)
    osm_id = int(osm_id_str)
    existing = session.execute(
        select(RawOsmPlace).where(
            RawOsmPlace.osm_type == osm_type,
            RawOsmPlace.osm_id == osm_id,
        )
    ).scalar_one_or_none()
    if existing is None:
        row = RawOsmPlace(
            osm_type=osm_type,
            osm_id=osm_id,
            license_name=place.license_name,
            license_url=place.license_url,
            attribution_text=place.attribution_text,
            name=place.name,
            osm_category_tag=place.raw_category,
            mapped_category=place.canonical_category,
            address_freeform=place.address_freeform,
            locality=place.locality,
            city=place.city,
            state=place.state,
            postcode=place.postcode,
            phones=place.phones,
            whatsapp_raw=place.whatsapp_raw,
            websites=place.websites,
            emails=place.emails,
            tags=place.raw_payload,
            latitude=place.latitude,
            longitude=place.longitude,
            osm_timestamp=place.source_timestamp,
            last_checked_at=place.checked_at,
        )
        session.add(row)
        session.flush()
        return int(row.id)

    existing.name = place.name
    existing.osm_category_tag = place.raw_category
    existing.mapped_category = place.canonical_category
    existing.address_freeform = place.address_freeform
    existing.locality = place.locality
    existing.city = place.city
    existing.state = place.state
    existing.postcode = place.postcode
    existing.phones = place.phones
    existing.whatsapp_raw = place.whatsapp_raw
    existing.websites = place.websites
    existing.emails = place.emails
    existing.tags = place.raw_payload
    existing.latitude = place.latitude
    existing.longitude = place.longitude
    existing.osm_timestamp = place.source_timestamp
    existing.last_checked_at = place.checked_at
    session.flush()
    return int(existing.id)


def _upsert_raw_foursquare(session: Session, place: CanonicalPlace) -> int:
    existing = session.execute(
        select(RawFoursquarePlace).where(
            RawFoursquarePlace.fsq_place_id == place.source_record_id
        )
    ).scalar_one_or_none()
    if existing is None:
        row = RawFoursquarePlace(
            fsq_place_id=place.source_record_id,
            release_date=place.release_version or "unknown",
            license_name=place.license_name,
            license_url=place.license_url,
            attribution_text=place.attribution_text,
            name=place.name,
            fsq_category_labels=place.taxonomy_hierarchy,
            mapped_category=place.canonical_category,
            address=place.address_freeform,
            locality=place.locality,
            city=place.city,
            state=place.state,
            postcode=place.postcode,
            country=place.country,
            tel=place.phones[0] if place.phones else None,
            website=place.websites[0] if place.websites else None,
            email=place.emails[0] if place.emails else None,
            latitude=place.latitude,
            longitude=place.longitude,
            date_refreshed=(place.raw_payload or {}).get("date_refreshed"),
            raw_payload=place.raw_payload,
            last_checked_at=place.checked_at,
        )
        session.add(row)
        session.flush()
        return int(row.id)

    existing.release_date = place.release_version or existing.release_date
    existing.name = place.name
    existing.fsq_category_labels = place.taxonomy_hierarchy
    existing.mapped_category = place.canonical_category
    existing.address = place.address_freeform
    existing.locality = place.locality
    existing.city = place.city
    existing.state = place.state
    existing.postcode = place.postcode
    existing.tel = place.phones[0] if place.phones else None
    existing.website = place.websites[0] if place.websites else None
    existing.email = place.emails[0] if place.emails else None
    existing.latitude = place.latitude
    existing.longitude = place.longitude
    existing.raw_payload = place.raw_payload
    existing.last_checked_at = place.checked_at
    session.flush()
    return int(existing.id)


def _to_candidate(place: CanonicalPlace, raw_table_id: int | None) -> CandidateRecord:
    phone_e164 = extract_first_valid_phone(place.phones)

    # Extract WhatsApp strictly from genuine published sources (never fabricate!)
    whatsapp_e164: str | None = None
    if place.whatsapp_raw:
        wa_url_num, _ = extract_whatsapp_from_urls([place.whatsapp_raw])
        whatsapp_e164 = wa_url_num or normalize_indian_phone(place.whatsapp_raw)
    if not whatsapp_e164:
        wa_from_links, _ = extract_whatsapp_from_urls(place.websites + place.socials)
        whatsapp_e164 = wa_from_links

    # Pick first valid non-WhatsApp website URL
    website_url: str | None = None
    website_domain: str | None = None
    for raw_url in place.websites:
        clean_url, domain = normalize_website(raw_url)
        if clean_url and domain and domain not in ("wa.me", "api.whatsapp.com", "web.whatsapp.com"):
            website_url = clean_url
            website_domain = domain
            break

    email: str | None = None
    for raw_email in place.emails:
        cleaned = normalize_email(raw_email)
        if cleaned:
            email = cleaned
            break

    pin_code = extract_pin_code(place.postcode, place.address_freeform)
    pin_state = classify_state_from_pin(pin_code)
    resolved_state = pin_state or place.state
    resolved_city = place.city
    if pin_state and pin_state != place.state and place.city == place.state:
        resolved_city = "Hyderabad" if (pin_code and pin_code.startswith("500")) else pin_state

    locality = extract_locality(
        place.locality, place.address_freeform, resolved_city, pin_code=pin_code
    )

    return CandidateRecord(
        business_name=place.name.strip(),
        normalized_name=normalize_name(place.name),
        category=place.canonical_category.strip().lower(),
        sub_category=place.raw_category,
        complete_address=place.address_freeform,
        locality=locality,
        city=resolved_city,
        state=resolved_state,
        pin_code=pin_code,
        latitude=place.latitude,
        longitude=place.longitude,
        phone_e164=phone_e164,
        whatsapp_e164=whatsapp_e164,
        email=email,
        website_url=website_url,
        website_domain=website_domain,
        source_name=place.source_name,
        source_record_id=place.source_record_id,
        source_url=place.source_url,
        license_name=place.license_name,
        attribution_text=place.attribution_text,
        is_odbl=place.is_odbl,
        checked_at=place.checked_at,
        raw_table_id=raw_table_id,
    )


def _business_to_candidate(biz: Business) -> CandidateRecord:
    return CandidateRecord(
        business_name=biz.business_name,
        normalized_name=biz.normalized_name,
        category=biz.category,
        latitude=biz.latitude,
        longitude=biz.longitude,
        phone_e164=biz.phone_e164,
        whatsapp_e164=biz.whatsapp_e164,
        email=biz.email,
        website_url=biz.website_url,
        website_domain=biz.website_domain,
        complete_address=biz.complete_address,
        locality=biz.locality,
        city=biz.city,
        state=biz.state,
        pin_code=biz.pin_code,
        sub_category=biz.sub_category,
        source_name=biz.primary_source,
    )


class IngestionPipeline:
    """Orchestrates open-data adapters -> separate raw tables -> suppression -> dedup -> businesses."""

    def run(
        self,
        session: Session,
        region: RegionConfig,
        categories: list[str],
        adapters: list[SourceAdapter],
        *,
        batch_size: int = 250,
    ) -> DataQualityReport:
        clean_categories = [c.strip().lower() for c in categories if c.strip()]
        all_cats = is_all_categories(clean_categories)
        report = DataQualityReport(
            region=region.slug,
            city=region.city or region.state or "All India",
            state=region.state or "India",
            categories=["all"] if all_cats else clean_categories,
        )

        # Load active suppression list once for O(1) lookups
        suppression_rules = SuppressionService.get_active_rule_sets(session)

        # Scope existing businesses for idempotent re-runs & dedup
        existing_stmt = select(Business).where(Business.is_suppressed.is_(False))
        if region.region_scope in ("city", "locality") and region.city:
            existing_stmt = existing_stmt.where(
                func.lower(Business.city) == region.city.lower()
            )
        elif region.region_scope == "state" and region.state:
            existing_stmt = existing_stmt.where(
                func.lower(Business.state) == region.state.lower()
            )

        existing_businesses = list(session.execute(existing_stmt).scalars().all())
        # Spatial bucketing grid (~0.01 deg ~ 1.1 km) for fast neighbor lookup
        grid: dict[tuple[int, int] | None, list[tuple[Business, CandidateRecord]]] = {}

        def _grid_key(lat: float | None, lon: float | None) -> tuple[int, int] | None:
            if lat is None or lon is None:
                return None
            return (int(lat * 100), int(lon * 100))

        def _add_to_grid(biz: Business, cand: CandidateRecord) -> None:
            key = _grid_key(cand.latitude, cand.longitude)
            grid.setdefault(key, []).append((biz, cand))

        def _neighbor_candidates(cand: CandidateRecord) -> list[tuple[Business, CandidateRecord]]:
            key = _grid_key(cand.latitude, cand.longitude)
            results: list[tuple[Business, CandidateRecord]] = []
            if key is None:
                for bucket in grid.values():
                    results.extend(bucket)
                return results
            lat_b, lon_b = key
            for dlat in (-1, 0, 1):
                for dlon in (-1, 0, 1):
                    results.extend(grid.get((lat_b + dlat, lon_b + dlon), ()))
            results.extend(grid.get(None, ()))
            return results

        # Also index by exact source_record_id for instant idempotent upsert
        by_source_key: dict[tuple[str, str], tuple[Business, CandidateRecord]] = {}

        for biz in existing_businesses:
            cand = _business_to_candidate(biz)
            _add_to_grid(biz, cand)
            for ref in biz.source_refs or []:
                if isinstance(ref, dict) and ref.get("source_name") and ref.get("source_record_id"):
                    by_source_key[(str(ref["source_name"]), str(ref["source_record_id"]))] = (biz, cand)

        for adapter in adapters:
            try:
                fetched = adapter.fetch(region, clean_categories)
            except Exception as exc:
                msg = f"{adapter.source_name} adapter failed: {exc}"
                logger.exception(msg)
                report.errors.append(msg)
                continue

            for idx, place in enumerate(fetched, start=1):
                if idx % batch_size == 0:
                    session.commit()
                    logger.info(
                        "Ingestion progress [%s / %s]: %d / %d records processed (added=%d, dupes=%d)",
                        region.display_label,
                        adapter.source_name,
                        idx,
                        len(fetched),
                        report.added_count,
                        report.duplicates_merged,
                    )

                # Step 1: Store in strictly separated raw source table
                raw_table_id: int | None = None
                if place.source_name == "overture_maps":
                    raw_table_id = _upsert_raw_overture(session, place)
                    report.raw_overture_ingested += 1
                elif place.source_name == "osm":
                    raw_table_id = _upsert_raw_osm(session, place)
                    report.raw_osm_ingested += 1
                elif place.source_name == "foursquare_os":
                    raw_table_id = _upsert_raw_foursquare(session, place)
                    report.raw_foursquare_ingested += 1
                else:
                    report.raw_other_ingested += 1

                # Step 2: Normalize candidate
                cand = _to_candidate(place, raw_table_id)

                # Step 3: Enforce suppression list BEFORE inserting/updating directory
                source_ids = [
                    place.source_record_id,
                    f"{place.source_name}:{place.source_record_id}",
                ]
                if suppression_rules.matches(
                    phone_e164=cand.phone_e164,
                    whatsapp_e164=cand.whatsapp_e164,
                    email=cand.email,
                    website_domain=cand.website_domain,
                    source_ids=source_ids,
                    business_name=cand.business_name,
                    city=cand.city,
                ):
                    report.suppressed_excluded += 1
                    continue

                # Step 4: Idempotent check on exact (source_name, source_record_id)
                skey = (cand.source_name, cand.source_record_id)
                if skey in by_source_key:
                    existing_biz, _ = by_source_key[skey]
                    merge_into_business(existing_biz, cand)
                    continue

                # Step 5: Spatial + phone + domain + fuzzy name deduplication
                matched_biz: Business | None = None
                for existing_biz, existing_cand in _neighbor_candidates(cand):
                    is_dup, _reason = are_records_duplicate(existing_cand, cand)
                    if is_dup:
                        matched_biz = existing_biz
                        break

                if matched_biz is not None:
                    merge_into_business(matched_biz, cand)
                    by_source_key[skey] = (matched_biz, _business_to_candidate(matched_biz))
                    report.duplicates_merged += 1
                    continue

                # Step 6: Insert new normalized business row
                new_biz = Business(
                    business_name=cand.business_name,
                    normalized_name=cand.normalized_name,
                    category=cand.category,
                    sub_category=cand.sub_category,
                    complete_address=cand.complete_address,
                    locality=cand.locality,
                    city=cand.city or cand.state or "India",
                    state=cand.state or "India",
                    pin_code=cand.pin_code,
                    country="IN",
                    latitude=cand.latitude,
                    longitude=cand.longitude,
                    phone_e164=cand.phone_e164,
                    phone_source=cand.source_name if cand.phone_e164 else None,
                    phone_source_url=cand.source_url if cand.phone_e164 else None,
                    phone_last_checked_at=cand.checked_at if cand.phone_e164 else None,
                    whatsapp_e164=cand.whatsapp_e164,
                    whatsapp_source=cand.source_name if cand.whatsapp_e164 else None,
                    whatsapp_source_url=cand.source_url if cand.whatsapp_e164 else None,
                    whatsapp_last_checked_at=cand.checked_at if cand.whatsapp_e164 else None,
                    email=cand.email,
                    email_source=cand.source_name if cand.email else None,
                    email_source_url=cand.source_url if cand.email else None,
                    email_last_checked_at=cand.checked_at if cand.email else None,
                    website_url=cand.website_url,
                    website_domain=cand.website_domain,
                    website_source=cand.source_name if cand.website_url else None,
                    website_source_url=cand.source_url if cand.website_url else None,
                    website_last_checked_at=cand.checked_at if cand.website_url else None,
                    primary_source=cand.source_name,
                    source_license=cand.license_name,
                    attribution_text=cand.attribution_text,
                    contains_osm_odbl=cand.is_odbl,
                    overture_record_id=cand.raw_table_id if cand.source_name == "overture_maps" else None,
                    osm_record_id=cand.raw_table_id if cand.source_name == "osm" else None,
                    foursquare_record_id=cand.raw_table_id if cand.source_name == "foursquare_os" else None,
                    source_refs=[
                        {
                            "source_name": cand.source_name,
                            "source_record_id": cand.source_record_id,
                            "source_url": cand.source_url,
                            "license_name": cand.license_name,
                            "checked_at": cand.checked_at.isoformat() if cand.checked_at else None,
                        }
                    ],
                    is_contact_verified=False,
                    is_suppressed=False,
                )
                session.add(new_biz)
                session.flush()
                report.added_count += 1
                new_cand = _business_to_candidate(new_biz)
                _add_to_grid(new_biz, new_cand)
                by_source_key[skey] = (new_biz, new_cand)

        session.commit()

        # Step 7: Compute final Data Quality Report from persisted directory state
        final_stmt = select(Business).where(Business.is_suppressed.is_(False))
        if region.region_scope in ("city", "locality") and region.city:
            final_stmt = final_stmt.where(
                func.lower(Business.city) == region.city.lower()
            )
        elif region.region_scope == "state" and region.state:
            final_stmt = final_stmt.where(
                func.lower(Business.state) == region.state.lower()
            )
        if not all_cats and clean_categories:
            final_stmt = final_stmt.where(func.lower(Business.category).in_(clean_categories))

        final_rows = session.execute(final_stmt).scalars().all()

        cat_counts: Counter[str] = Counter()
        src_counts: Counter[str] = Counter()
        loc_counts: Counter[str] = Counter()

        for biz in final_rows:
            if suppression_rules.matches_business(biz):
                continue
            report.total_businesses_in_region += 1
            cat_counts[biz.category] += 1
            src_counts[biz.primary_source] += 1
            if biz.phone_e164:
                report.with_phone += 1
            if biz.website_url:
                report.with_website += 1
            if biz.whatsapp_e164:
                report.with_whatsapp += 1
            if biz.email:
                report.with_email += 1
            if biz.locality:
                report.with_locality += 1
                loc_counts[biz.locality] += 1
            if biz.pin_code:
                report.with_pin_code += 1

        report.by_category = dict(cat_counts)
        report.by_source = dict(src_counts)
        report.top_localities = [
            {"locality": loc, "count": cnt} for loc, cnt in loc_counts.most_common(10)
        ]
        return report
