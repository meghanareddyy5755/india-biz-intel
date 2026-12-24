import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb

from backend.adapters.base import CanonicalPlace, SourceAdapter
from backend.adapters.locations import RegionConfig, is_all_categories, resolve_state
from backend.config import get_settings

logger = logging.getLogger(__name__)

_FSQ_CATEGORY_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "cafe",
        (
            "cafe",
            "coffee",
            "tea house",
            "tea room",
            "bakery",
            "patisserie",
            "dessert",
            "juice",
            "bubble tea",
            "bistro",
            "snack",
            "ice cream",
            "pastry",
            "sweet shop",
        ),
    ),
    (
        "gym",
        (
            "gym",
            "fitness",
            "yoga",
            "pilates",
            "crossfit",
            "boxing",
            "martial arts",
            "health club",
            "sports club",
        ),
    ),
    (
        "restaurant",
        (
            "restaurant",
            "diner",
            "fast food",
            "pizzeria",
            "biryani",
            "dhaba",
            "food court",
            "eatery",
            "steakhouse",
            "kebab",
            "burger",
            "noodle",
        ),
    ),
    (
        "clinic",
        (
            "clinic",
            "dentist",
            "dental",
            "doctor",
            "physician",
            "hospital",
            "medical",
            "optometrist",
            "physiotherap",
            "dermatolog",
            "pediatric",
            "diagnostic",
            "lab",
            "ayurved",
        ),
    ),
    (
        "salon",
        (
            "salon",
            "barber",
            "hairdresser",
            "beauty",
            "nail",
            "spa",
            "massage",
            "makeup",
            "parlor",
            "parlour",
        ),
    ),
    (
        "hotel",
        (
            "hotel",
            "resort",
            "motel",
            "hostel",
            "guest house",
            "lodging",
            "lodge",
            "bed and breakfast",
            "inn",
            "homestay",
        ),
    ),
)


def map_fsq_labels_to_canonical(
    labels: list[str],
    *,
    allow_unmapped: bool = False,
) -> tuple[str | None, str | None]:
    """Map Foursquare `fsq_category_labels` strings to canonical category."""
    if not labels:
        return ("general", None) if allow_unmapped else (None, None)

    joined = " | ".join(str(lbl) for lbl in labels if lbl)
    joined_lower = joined.lower()
    raw_label = str(labels[0]) if labels[0] else None

    for canonical, keywords in _FSQ_CATEGORY_KEYWORDS:
        if any(kw in joined_lower for kw in keywords):
            return canonical, raw_label

    if allow_unmapped:
        leaf = raw_label.split(">")[-1].strip().lower().replace(" ", "_") if raw_label else "general"
        return leaf or "general", raw_label
    return None, raw_label


class FoursquareOSAdapter(SourceAdapter):
    """Optional Foursquare Open Source Places adapter (Apache-2.0).

    Reads `hf://datasets/foursquare/fsq-os-places/release/dt=2026-12-17/places/parquet/*.parquet`
    via DuckDB when `HF_TOKEN` is set in `.env`. Gracefully returns `[]` if `HF_TOKEN` is blank.
    NEVER loads DuckDB's `spatial` extension.
    """

    source_name = "foursquare_os"
    license_name = "Apache-2.0"
    license_url = "https://www.apache.org/licenses/LICENSE-2.0"
    attribution_text = "Foursquare Open Source Places"

    def __init__(
        self,
        *,
        hf_token: str | None = None,
        release_date: str | None = None,
        parquet_glob: str | None = None,
        local_parquet_path: str | Path | None = None,
        limit: int | None = None,
    ) -> None:
        settings = get_settings()
        self.hf_token = (hf_token if hf_token is not None else settings.hf_token).strip()
        self.release_date = release_date or settings.foursquare_release_date
        template = parquet_glob or settings.foursquare_parquet_glob
        self.parquet_glob = template.format(release_date=self.release_date)
        self.local_parquet_path = Path(local_parquet_path) if local_parquet_path else None
        self.limit = limit

    def fetch(self, region: RegionConfig, categories: list[str]) -> list[CanonicalPlace]:
        use_local = bool(
            self.local_parquet_path
            and self.local_parquet_path.is_file()
            and self.local_parquet_path.stat().st_size > 0
        )

        if not use_local and not self.hf_token:
            logger.info(
                "Skipping Foursquare OS Places adapter: HF_TOKEN is not configured."
            )
            return []

        all_cats = is_all_categories(categories)
        allowed_categories = {c.strip().lower() for c in categories if c.strip()}
        min_lon, min_lat, max_lon, max_lat = region.bbox

        con = duckdb.connect(database=":memory:")
        try:
            if use_local:
                assert self.local_parquet_path is not None
                source_path = str(self.local_parquet_path.resolve()).replace("\\", "/").replace("'", "''")
            else:
                con.execute("INSTALL httpfs; LOAD httpfs;")
                escaped_token = self.hf_token.replace("'", "''")
                con.execute(
                    f"CREATE OR REPLACE SECRET hf_fsq (TYPE HUGGINGFACE, TOKEN '{escaped_token}');"
                )
                source_path = self.parquet_glob.replace("'", "''")

            limit_clause = f"LIMIT {int(self.limit) * 3}" if self.limit and self.limit > 0 else ""
            query = f"""
                SELECT
                    fsq_place_id,
                    name,
                    latitude,
                    longitude,
                    address,
                    locality,
                    region,
                    postcode,
                    country,
                    tel,
                    website,
                    email,
                    fsq_category_labels,
                    date_refreshed,
                    date_closed
                FROM read_parquet('{source_path}')
                WHERE longitude BETWEEN ? AND ?
                  AND latitude BETWEEN ? AND ?
                  AND (country IS NULL OR upper(country) = 'IN')
                  AND date_closed IS NULL
                  AND name IS NOT NULL
                {limit_clause}
            """
            cursor = con.execute(query, [min_lon, max_lon, min_lat, max_lat])
            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()
        finally:
            con.close()

        now = datetime.now(timezone.utc)
        places: list[CanonicalPlace] = []

        for raw_row in rows:
            if self.limit and len(places) >= self.limit:
                break

            rec: dict[str, Any] = dict(zip(columns, raw_row, strict=False))
            name = str(rec.get("name") or "").strip()
            if not name:
                continue

            raw_region = str(rec.get("region") or "").strip() or None
            resolved_row_state = resolve_state(raw_region) if raw_region else None
            if region.region_scope == "state" and region.state:
                if raw_region and resolved_row_state and resolved_row_state.name != region.state:
                    continue

            raw_labels = rec.get("fsq_category_labels") or []
            labels = [str(x).strip() for x in raw_labels if x]
            canonical, raw_cat_label = map_fsq_labels_to_canonical(
                labels, allow_unmapped=all_cats
            )
            if canonical is None:
                continue
            if not all_cats and canonical not in allowed_categories:
                continue

            raw_locality = str(rec.get("locality") or "").strip() or None
            if region.region_scope in ("city", "locality") and region.city:
                place_city = region.city
                place_state = region.state or (resolved_row_state.name if resolved_row_state else "India")
            elif region.region_scope == "state":
                place_state = region.state or (resolved_row_state.name if resolved_row_state else "India")
                place_city = raw_locality or place_state
            else:
                place_state = resolved_row_state.name if resolved_row_state else (raw_region or "India")
                place_city = raw_locality or place_state

            fsq_id = str(rec["fsq_place_id"])
            tel_val = str(rec["tel"]).strip() if rec.get("tel") else ""
            web_val = str(rec["website"]).strip() if rec.get("website") else ""
            email_val = str(rec["email"]).strip() if rec.get("email") else ""

            places.append(
                CanonicalPlace(
                    source_name=self.source_name,
                    source_record_id=fsq_id,
                    source_url=f"https://huggingface.co/datasets/foursquare/fsq-os-places",
                    license_name=self.license_name,
                    license_url=self.license_url,
                    attribution_text=self.attribution_text,
                    is_odbl=False,
                    name=name,
                    canonical_category=canonical,
                    raw_category=raw_cat_label,
                    basic_category=canonical,
                    taxonomy_hierarchy=labels,
                    address_freeform=str(rec.get("address") or "").strip() or None,
                    locality=raw_locality,
                    city=place_city,
                    state=place_state,
                    postcode=str(rec.get("postcode") or "").strip() or None,
                    country=str(rec.get("country") or "IN").strip() or "IN",
                    latitude=float(rec["latitude"]) if rec.get("latitude") is not None else None,
                    longitude=float(rec["longitude"]) if rec.get("longitude") is not None else None,
                    phones=[tel_val] if tel_val else [],
                    websites=[web_val] if web_val else [],
                    emails=[email_val] if email_val else [],
                    release_version=self.release_date,
                    raw_payload={
                        "fsq_place_id": fsq_id,
                        "fsq_category_labels": labels,
                        "region": raw_region,
                        "date_refreshed": str(rec.get("date_refreshed") or "") or None,
                    },
                    checked_at=now,
                )
            )

        logger.info(
            "Foursquare OS adapter returned %d records for %s",
            len(places),
            region.display_label,
        )
        return places
