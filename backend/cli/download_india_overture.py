import argparse
import logging
import time
from pathlib import Path

import duckdb

from backend.adapters.locations import CATEGORY_DEFINITIONS, INDIA_BBOX, is_all_categories
from backend.adapters.overture import OverturePlacesAdapter
from backend.config import get_settings

logger = logging.getLogger(__name__)


def download_india_overture_parquet(
    *,
    output_path: str | Path | None = None,
    release: str | None = None,
    categories: list[str] | None = None,
) -> Path:
    """Download Overture Maps Places snapshot for all of India to a local ZSTD Parquet file."""
    settings = get_settings()
    target = Path(output_path or settings.overture_local_parquet_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    adapter = OverturePlacesAdapter(release=release)
    resolved_release = adapter.resolve_release()
    parquet_glob = adapter._build_parquet_glob(resolved_release)
    min_lon, min_lat, max_lon, max_lat = INDIA_BBOX
    use_all = is_all_categories(categories)

    t0 = time.monotonic()
    con = duckdb.connect(database=":memory:")
    try:
        con.execute("INSTALL httpfs; LOAD httpfs;")
        con.execute(f"SET s3_region = '{adapter.s3_region}';")

        escaped_glob = parquet_glob.replace("'", "''")
        schema_rows = con.execute(
            f"DESCRIBE SELECT * FROM read_parquet('{escaped_glob}', hive_partitioning = 1) LIMIT 0"
        ).fetchall()
        col_names = {str(r[0]) for r in schema_rows}

        has_taxonomy = "taxonomy" in col_names
        has_basic = "basic_category" in col_names
        has_emails = "emails" in col_names
        has_socials = "socials" in col_names
        has_operating_status = "operating_status" in col_names
        has_confidence = "confidence" in col_names
        has_sources = "sources" in col_names

        if has_taxonomy:
            primary_expr = "taxonomy.primary"
            hierarchy_expr = "taxonomy.hierarchy"
            alternates_expr = "taxonomy.alternates"
        else:
            primary_expr = "categories.primary"
            hierarchy_expr = "CAST([] AS VARCHAR[])"
            alternates_expr = "categories.alternate"

        basic_expr = "basic_category" if has_basic else "NULL::VARCHAR"
        emails_expr = "emails" if has_emails else "CAST([] AS VARCHAR[])"
        socials_expr = "socials" if has_socials else "CAST([] AS VARCHAR[])"
        status_expr = "operating_status" if has_operating_status else "NULL::VARCHAR"
        confidence_expr = "confidence" if has_confidence else "NULL::DOUBLE"
        sources_expr = "sources" if has_sources else "NULL"
        lat_expr = "(bbox.ymin + bbox.ymax) / 2.0"
        lon_expr = "(bbox.xmin + bbox.xmax) / 2.0"

        cat_clause = ""
        if not use_all and categories:
            terms: list[str] = []
            for cat in categories:
                key = cat.strip().lower()
                defn = CATEGORY_DEFINITIONS.get(key)
                if defn:
                    terms.extend(defn.overture_terms)
                else:
                    terms.append(key)
            terms_sql = ", ".join("'" + t.replace("'", "''") + "'" for t in sorted(set(terms)))
            clauses = [f"lower({primary_expr}) IN ({terms_sql})"]
            if has_basic:
                clauses.append(f"lower({basic_expr}) IN ({terms_sql})")
            cat_clause = "AND (" + " OR ".join(clauses) + ")"

        status_clause = (
            "AND (operating_status IS NULL OR lower(operating_status) = 'open')"
            if has_operating_status
            else ""
        )

        escaped_out = str(target.resolve()).replace("\\", "/").replace("'", "''")
        escaped_rel = resolved_release.replace("'", "''")

        sql = f"""
            COPY (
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
                    {lon_expr} AS longitude,
                    '{escaped_rel}' AS release_version
                FROM read_parquet('{escaped_glob}', filename = true, hive_partitioning = 1)
                WHERE bbox.xmin BETWEEN {min_lon} AND {max_lon}
                  AND bbox.ymin BETWEEN {min_lat} AND {max_lat}
                  AND addresses[1].country = 'IN'
                  AND names.primary IS NOT NULL
                  {status_clause}
                  {cat_clause}
            ) TO '{escaped_out}' (FORMAT PARQUET, COMPRESSION ZSTD);
        """

        print(
            f"Downloading Overture Maps Places ({resolved_release}) for all of India "
            f"(bbox={INDIA_BBOX}, categories={'all' if use_all else categories}) -> {target} ..."
        )
        con.execute(sql)

        row_count = int(
            con.execute(f"SELECT COUNT(*) FROM read_parquet('{escaped_out}')").fetchone()[0]
        )
    finally:
        con.close()

    elapsed = round(time.monotonic() - t0, 1)
    size_mb = round(target.stat().st_size / (1024 * 1024), 2) if target.exists() else 0.0
    print("=" * 68)
    print("ALL-INDIA OVERTURE PARQUET SNAPSHOT COMPLETE")
    print("=" * 68)
    print(f"Release version : {resolved_release}")
    print(f"Output file     : {target.resolve()}")
    print(f"Total rows      : {row_count:,}")
    print(f"File size       : {size_mb:.2f} MB (ZSTD compressed)")
    print(f"Elapsed time    : {elapsed:.1f}s")
    print("=" * 68)
    return target


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description="Download all-India Overture Maps Places into a compressed local Parquet snapshot."
    )
    parser.add_argument(
        "--output",
        default=settings.overture_local_parquet_path,
        help=f"Destination Parquet path (default: {settings.overture_local_parquet_path})",
    )
    parser.add_argument(
        "--release",
        default=settings.overture_release,
        help="Overture release version or 'latest'",
    )
    parser.add_argument(
        "--categories",
        nargs="+",
        default=["all"],
        help="Categories to include or 'all' for every Indian business (default: all)",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    download_india_overture_parquet(
        output_path=args.output,
        release=args.release,
        categories=args.categories,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
