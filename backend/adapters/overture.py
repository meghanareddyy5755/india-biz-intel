import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import httpx

from backend.adapters.base import CanonicalPlace, SourceAdapter
from backend.adapters.locations import (
    CATEGORY_DEFINITIONS,
    RegionConfig,
    is_all_categories,
    map_overture_term_to_canonical,
    resolve_state,
)
from backend.config import get_settings
from backend.services.normalization import classify_state_from_pin, extract_pin_code

logger = logging.getLogger(__name__)


def _to_str_list(value: Any) -> list[str]:
    if not value:
        return []
    result: list[str] = []
    for item in value:
        if item is not None:
            s = str(item).strip()
            if s:
                result.append(s)
    return result


def _to_source_list(value: Any) -> list[dict[str, Any]]:
    if not value:
        return []
    result: list[dict[str, Any]] = []
    for item in value:
        if isinstance(item, dict):
            result.append(
                {
                    k: (str(v) if isinstance(v, datetime) else v)
                    for k, v in item.items()
                }
            )
        elif item is not None:
            result.append({"raw": str(item)})
    return result


class OverturePlacesAdapter(SourceAdapter):
    """DuckDB adapter reading Overture Maps Places (local Parquet snapshot first, S3 fallback).

    Automatically detects:
    - Local flattened snapshot (`data/india_overture_places.parquet`) for sub-second queries
    - Overture 2025/2026 `taxonomy` + `basic_category` vs legacy `categories` schema on S3
    - Always uses `(bbox.ymin + bbox.ymax) / 2.0` and `(bbox.xmin + bbox.xmax) / 2.0`
      for Point lat/lon without loading DuckDB's `spatial` extension.
    """

    source_name = "overture_maps"
    license_name = "CDLA-Permissive-2.0"
    license_url = "https://cdla.dev/permissive-2-0/"
    attribution_text = "Overture Maps Foundation"

    def __init__(
        self,
        *,
        release: str | None = None,
        s3_bucket: str | None = None,
        s3_region: str | None = None,
        stac_catalog_url: str | None = None,
        fallback_release: str | None = None,
        local_parquet_path: str | Path | None = None,
        limit: int | None = None,
    ) -> None:
        settings = get_settings()
        self.configured_release = release or settings.overture_release
        self.s3_bucket = (s3_bucket or settings.overture_s3_bucket).rstrip("/")
        self.s3_region = s3_region or settings.overture_s3_region
        self.stac_catalog_url = stac_catalog_url or settings.overture_stac_catalog_url
        self.fallback_release = fallback_release or settings.overture_fallback_release
        self.local_parquet_path = Path(
            local_parquet_path
            if local_parquet_path is not None
            else settings.overture_local_parquet_path
        )
        self.limit = limit
        self.resolved_release: str | None = None
        self.last_source_mode: str = "uninitialized"

    def _has_local_snapshot(self) -> bool:
        try:
            return self.local_parquet_path.is_file() and self.local_parquet_path.stat().st_size > 0
        except OSError:
            return False

    def resolve_release(self) -> str:
        """Resolve latest Overture release from STAC catalog when configured as 'latest'."""
        if self.configured_release and self.configured_release.lower() != "latest":
            self.resolved_release = self.configured_release
            return self.resolved_release

        try:
            with httpx.Client(timeout=20.0, follow_redirects=True) as client:
                resp = client.get(self.stac_catalog_url)
                resp.raise_for_status()
                latest = resp.json().get("latest")
                if latest and isinstance(latest, str):
                    self.resolved_release = latest.strip()
                    logger.info("Resolved latest Overture release from STAC: %s", self.resolved_release)
                    return self.resolved_release
        except Exception as exc:
            logger.warning(
                "Could not resolve latest Overture release from %s (%s); using fallback %s",
                self.stac_catalog_url,
                exc,
                self.fallback_release,
            )

        self.resolved_release = self.fallback_release
        return self.resolved_release

    def _collect_terms(self, categories: list[str]) -> list[str]:
        terms: list[str] = []
        for cat in categories:
            key = cat.strip().lower()
            definition = CATEGORY_DEFINITIONS.get(key)
            if definition:
                terms.extend(definition.overture_terms)
            else:
                terms.append(key)
        return sorted(set(terms))

    def _build_parquet_glob(self, release: str) -> str:
        return f"{self.s3_bucket}/release/{release}/theme=places/type=place/*"

    def _build_local_query(
        self,
        local_path: Path,
        col_names: set[str],
        terms: list[str],
        *,
        all_cats: bool,
        country_only: bool,
        limit: int | None,
    ) -> str:
        escaped_path = str(local_path.resolve()).replace("\\", "/").replace("'", "''")
        where_parts = [
            "longitude BETWEEN ? AND ?",
            "latitude BETWEEN ? AND ?",
            "name IS NOT NULL",
        ]
        if country_only and "addr_country" in col_names:
            where_parts.append("(addr_country IS NULL OR addr_country = 'IN')")
        if not all_cats and terms:
            terms_sql = ", ".join("'" + t.replace("'", "''") + "'" for t in terms)
            cat_clauses = [f"lower(primary_category) IN ({terms_sql})"]
            if "basic_category" in col_names:
                cat_clauses.append(f"lower(basic_category) IN ({terms_sql})")
            where_parts.append("(" + " OR ".join(cat_clauses) + ")")

        rel_expr = "release_version" if "release_version" in col_names else "'local_snapshot'"
        order_limit = ""
        if limit and limit > 0:
            order_limit = f"ORDER BY confidence DESC NULLS LAST LIMIT {int(limit)}"

        return f"""
            SELECT
                id,
                name,
                primary_category,
                basic_category,
                taxonomy_hierarchy,
                alternate_categories,
                confidence,
                operating_status,
                address_freeform,
                addr_locality,
                addr_region,
                addr_postcode,
                addr_country,
                phones,
                websites,
                socials,
                emails,
                sources,
                latitude,
                longitude,
                {rel_expr} AS release_version
            FROM read_parquet('{escaped_path}')
            WHERE {' AND '.join(where_parts)}
            {order_limit}
        """

    def _build_query(
        self,
        parquet_glob: str,
        col_names: set[str],
        terms: list[str],
        *,
        all_cats: bool = False,
        country_filter: bool = False,
        limit: int | None = None,
    ) -> str:
        has_taxonomy = "taxonomy" in col_names
        has_basic = "basic_category" in col_names
        has_categories = "categories" in col_names
        has_emails = "emails" in col_names
        has_socials = "socials" in col_names
        has_operating_status = "operating_status" in col_names
        has_confidence = "confidence" in col_names
        has_sources = "sources" in col_names

        if has_taxonomy:
            primary_expr = "taxonomy.primary"
            hierarchy_expr = "taxonomy.hierarchy"
            alternates_expr = "taxonomy.alternates"
        elif has_categories:
            primary_expr = "categories.primary"
            hierarchy_expr = "CAST([] AS VARCHAR[])"
            alternates_expr = "categories.alternate"
        else:
            raise RuntimeError(
                f"Unexpected Overture Places schema; columns found: {sorted(col_names)}"
            )

        basic_expr = "basic_category" if has_basic else "NULL::VARCHAR"
        emails_expr = "emails" if has_emails else "CAST([] AS VARCHAR[])"
        socials_expr = "socials" if has_socials else "CAST([] AS VARCHAR[])"
        status_expr = "operating_status" if has_operating_status else "NULL::VARCHAR"
        confidence_expr = "confidence" if has_confidence else "NULL::DOUBLE"
        sources_expr = "sources" if has_sources else "NULL"

        category_where = ""
        if not all_cats and terms:
            terms_sql = ", ".join("'" + t.replace("'", "''") + "'" for t in terms)
            filter_clauses = [f"lower({primary_expr}) IN ({terms_sql})"]
            if has_basic:
                filter_clauses.append(f"lower({basic_expr}) IN ({terms_sql})")
            category_where = "AND (" + " OR ".join(filter_clauses) + ")"

        status_where = (
            "AND (operating_status IS NULL OR lower(operating_status) = 'open')"
            if has_operating_status
            else ""
        )
        country_where = "AND addresses[1].country = 'IN'" if country_filter else ""

        lat_expr = "(bbox.ymin + bbox.ymax) / 2.0"
        lon_expr = "(bbox.xmin + bbox.xmax) / 2.0"

        order_limit = ""
        if limit and limit > 0:
            order_limit = f"ORDER BY {confidence_expr} DESC NULLS LAST LIMIT {int(limit)}"

        escaped_glob = parquet_glob.replace("'", "''")
        return f"""
            SELECT
                id,
                names.primary AS name,
                {primary_expr} AS primary_category,
                {basic_expr} AS basic_category,
                {hierarchy_expr} AS taxonomy_hierarchy,
                {alternates_expr} AS alternate_categories,
                {confidence_expr} AS confidence,
                {status_expr} AS operating_status,
                addresses[1].freeform AS address_freeform,
                addresses[1].locality AS addr_locality,
                addresses[1].region AS addr_region,
                addresses[1].postcode AS addr_postcode,
                addresses[1].country AS addr_country,
                phones,
                websites,
                {socials_expr} AS socials,
                {emails_expr} AS emails,
                {sources_expr} AS sources,
                {lat_expr} AS latitude,
                {lon_expr} AS longitude
            FROM read_parquet('{escaped_glob}', filename = true, hive_partitioning = 1)
            WHERE bbox.xmin BETWEEN ? AND ?
              AND bbox.ymin BETWEEN ? AND ?
              AND names.primary IS NOT NULL
              {country_where}
              {category_where}
              {status_where}
            {order_limit}
        """

    def fetch(self, region: RegionConfig, categories: list[str]) -> list[CanonicalPlace]:
        all_cats = is_all_categories(categories)
        terms = [] if all_cats else self._collect_terms(categories)
        min_lon, min_lat, max_lon, max_lat = region.bbox
        country_filter = region.region_scope in ("state", "country")

        # Over-fetch slightly when state-level filtering applies so post-filter hits limit cleanly
        sql_limit = None
        if self.limit and self.limit > 0:
            sql_limit = self.limit * 2 if region.region_scope == "state" else self.limit

        use_local = self._has_local_snapshot()
        con = duckdb.connect(database=":memory:")
        release = "local_snapshot"

        try:
            if use_local:
                self.last_source_mode = "local_parquet"
                escaped_local = str(self.local_parquet_path.resolve()).replace("\\", "/").replace("'", "''")
                logger.info(
                    "Querying LOCAL Parquet snapshot %s bbox=%s categories=%s limit=%s",
                    self.local_parquet_path,
                    region.bbox,
                    "all" if all_cats else categories,
                    self.limit,
                )
                schema_rows = con.execute(
                    f"DESCRIBE SELECT * FROM read_parquet('{escaped_local}') LIMIT 0"
                ).fetchall()
                col_names = {str(r[0]) for r in schema_rows}
                query = self._build_local_query(
                    self.local_parquet_path,
                    col_names,
                    terms,
                    all_cats=all_cats,
                    country_only=country_filter,
                    limit=sql_limit,
                )
                cursor = con.execute(query, [min_lon, max_lon, min_lat, max_lat])
            else:
                self.last_source_mode = "overture_s3"
                release = self.resolve_release()
                parquet_glob = self._build_parquet_glob(release)
                logger.info(
                    "Querying Overture S3 release=%s bbox=%s categories=%s limit=%s",
                    release,
                    region.bbox,
                    "all" if all_cats else categories,
                    self.limit,
                )
                con.execute("INSTALL httpfs; LOAD httpfs;")
                con.execute(f"SET s3_region = '{self.s3_region}';")

                escaped_glob = parquet_glob.replace("'", "''")
                schema_rows = con.execute(
                    f"DESCRIBE SELECT * FROM read_parquet('{escaped_glob}', hive_partitioning = 1) LIMIT 0"
                ).fetchall()
                col_names = {str(r[0]) for r in schema_rows}
                logger.info("Overture schema columns detected: %s", sorted(col_names))

                query = self._build_query(
                    parquet_glob,
                    col_names,
                    terms,
                    all_cats=all_cats,
                    country_filter=country_filter,
                    limit=sql_limit,
                )
                cursor = con.execute(query, [min_lon, max_lon, min_lat, max_lat])

            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()
        finally:
            con.close()

        allowed_categories = {c.strip().lower() for c in categories if c.strip()}
        now = datetime.now(timezone.utc)
        places: list[CanonicalPlace] = []

        for raw_row in rows:
            if self.limit and len(places) >= self.limit:
                break

            rec = dict(zip(columns, raw_row, strict=False))
            name = str(rec.get("name") or "").strip()
            if not name:
                continue

            # State-level filtering on addr_region & India Post PIN prefix (prevents bbox bleed across borders)
            raw_region = str(rec.get("addr_region") or "").strip() or None
            resolved_row_state = resolve_state(raw_region) if raw_region else None
            row_pin = extract_pin_code(
                str(rec.get("addr_postcode") or "").strip() or None,
                str(rec.get("address_freeform") or "").strip() or None,
            )
            pin_state = classify_state_from_pin(row_pin)

            if region.region_scope == "state" and region.state:
                if pin_state and pin_state != region.state:
                    continue
                if raw_region and resolved_row_state and resolved_row_state.name != region.state:
                    continue
                if raw_region and not resolved_row_state:
                    # Skip clearly foreign/non-matching region tags if region is non-empty
                    if raw_region.lower() not in (region.state.lower(), (region.state_iso_code or "").lower()):
                        continue

            primary_cat = rec.get("primary_category")
            basic_cat = rec.get("basic_category")
            hierarchy = _to_str_list(rec.get("taxonomy_hierarchy"))
            alternates = _to_str_list(rec.get("alternate_categories"))

            canonical = map_overture_term_to_canonical(
                primary_cat,
                basic_cat,
                hierarchy,
                alternates,
                allow_unmapped=all_cats,
            )
            if canonical is None:
                continue
            if not all_cats and canonical not in allowed_categories:
                continue

            raw_locality = str(rec["addr_locality"]).strip() if rec.get("addr_locality") else None
            row_release = str(rec.get("release_version") or release)

            # Determine city & state cleanly across locality/city/state/country scopes
            if region.region_scope in ("city", "locality") and region.city:
                place_city = region.city
                place_state = region.state or (resolved_row_state.name if resolved_row_state else "India")
                place_locality = raw_locality
            elif region.region_scope == "state":
                place_state = region.state or (resolved_row_state.name if resolved_row_state else "India")
                place_city = raw_locality or place_state
                place_locality = raw_locality
            else:
                place_state = (
                    resolved_row_state.name
                    if resolved_row_state
                    else (raw_region or "India")
                )
                place_city = raw_locality or place_state
                place_locality = raw_locality

            overture_id = str(rec["id"])
            places.append(
                CanonicalPlace(
                    source_name=self.source_name,
                    source_record_id=overture_id,
                    source_url=f"https://docs.overturemaps.org/guides/places/#release-{row_release}",
                    license_name=self.license_name,
                    license_url=self.license_url,
                    attribution_text=self.attribution_text,
                    is_odbl=False,
                    name=name,
                    canonical_category=canonical,
                    raw_category=str(primary_cat) if primary_cat else None,
                    basic_category=str(basic_cat) if basic_cat else None,
                    taxonomy_hierarchy=hierarchy,
                    alternate_categories=alternates,
                    confidence=float(rec["confidence"]) if rec.get("confidence") is not None else None,
                    operating_status=str(rec["operating_status"]) if rec.get("operating_status") else None,
                    address_freeform=str(rec["address_freeform"]).strip() if rec.get("address_freeform") else None,
                    locality=place_locality,
                    city=place_city,
                    state=place_state,
                    postcode=str(rec["addr_postcode"]).strip() if rec.get("addr_postcode") else None,
                    country=str(rec.get("addr_country") or "IN").strip() or "IN",
                    latitude=float(rec["latitude"]) if rec.get("latitude") is not None else None,
                    longitude=float(rec["longitude"]) if rec.get("longitude") is not None else None,
                    phones=_to_str_list(rec.get("phones")),
                    websites=_to_str_list(rec.get("websites")),
                    socials=_to_str_list(rec.get("socials")),
                    emails=_to_str_list(rec.get("emails")),
                    release_version=row_release,
                    source_datasets=_to_source_list(rec.get("sources")),
                    raw_payload={
                        "id": overture_id,
                        "primary_category": primary_cat,
                        "basic_category": basic_cat,
                        "addr_region": raw_region,
                        "addr_locality": raw_locality,
                    },
                    checked_at=now,
                )
            )

        logger.info(
            "Overture Places adapter (%s) returned %d records for %s",
            self.last_source_mode,
            len(places),
            region.display_label,
        )
        return places
