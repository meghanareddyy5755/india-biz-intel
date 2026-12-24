import argparse
import json
import logging
import sys

from backend.adapters.base import SourceAdapter
from backend.adapters.foursquare import FoursquareOSAdapter
from backend.adapters.locations import resolve_region
from backend.adapters.osm import OsmOverpassAdapter
from backend.adapters.overture import OverturePlacesAdapter
from backend.config import get_settings
from backend.db.session import SessionLocal, init_db
from backend.services.ingestion import IngestionPipeline


def _parse_bbox(raw: str) -> tuple[float, float, float, float]:
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("bbox must be min_lon,min_lat,max_lon,max_lat")
    return (float(parts[0]), float(parts[1]), float(parts[2]), float(parts[3]))


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description="Ingest open business data (Overture Maps + OSM) for any Indian locality, city, state/UT, or all of India."
    )
    parser.add_argument("--city", default=None, help="City preset or name (e.g. hyderabad, kokapet, indore, chennai, warangal)")
    parser.add_argument("--state", default=None, help="Indian State or UT name/code (e.g. 'Madhya Pradesh', 'MP', 'Maharashtra')")
    parser.add_argument("--locality", default=None, help="Optional locality filter name")
    parser.add_argument("--all-india", action="store_true", help="Ingest across all of India (best with local Parquet snapshot)")
    parser.add_argument("--bbox", type=_parse_bbox, default=None, help="Custom bbox: min_lon,min_lat,max_lon,max_lat")
    parser.add_argument(
        "--categories",
        nargs="+",
        default=settings.default_category_list,
        help="Categories to ingest (cafe gym restaurant clinic salon hotel, or 'all')",
    )
    parser.add_argument("--limit", type=int, default=None, help="Optional max records to fetch from Overture")
    parser.add_argument("--batch-size", type=int, default=250, help="DB commit batch size (default: 250)")
    parser.add_argument("--skip-overture", action="store_true", help="Skip Overture Maps DuckDB ingestion")
    parser.add_argument("--skip-osm", action="store_true", help="Skip OSM Overpass ingestion")
    parser.add_argument("--skip-foursquare", action="store_true", help="Skip optional Foursquare OS ingestion")
    parser.add_argument("--include-osm", action="store_true", help="Force OSM Overpass even on state/all-india scope")
    parser.add_argument("--json-report", action="store_true", help="Output report as JSON")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    city_arg = args.city
    if not city_arg and not args.state and not args.all_india and not args.bbox:
        city_arg = settings.default_city

    region = resolve_region(
        city_arg,
        state=args.state,
        locality=args.locality,
        bbox=args.bbox,
        all_india=args.all_india,
    )
    init_db()

    adapters: list[SourceAdapter] = []
    if not args.skip_overture:
        adapters.append(OverturePlacesAdapter(limit=args.limit))

    skip_osm_auto = region.region_scope in ("state", "country") and not args.include_osm
    if not args.skip_osm and not skip_osm_auto:
        adapters.append(OsmOverpassAdapter())
    elif skip_osm_auto:
        logging.getLogger(__name__).info(
            "Skipping OSM Overpass for %s scope (use --include-osm to override).",
            region.region_scope,
        )

    if not args.skip_foursquare and settings.hf_token.strip():
        adapters.append(FoursquareOSAdapter(limit=args.limit))

    if not adapters:
        print("Error: no source adapters selected; nothing to run.", file=sys.stderr)
        return 1

    pipeline = IngestionPipeline()
    session = SessionLocal()
    try:
        report = pipeline.run(
            session,
            region,
            args.categories,
            adapters,
            batch_size=max(1, args.batch_size),
        )
    finally:
        session.close()

    if args.json_report:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(report.format_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
