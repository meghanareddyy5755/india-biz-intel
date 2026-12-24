import argparse
import json
import logging

from backend.config import get_settings
from backend.db.session import SessionLocal, init_db
from backend.enrichment.worker import EnrichmentWorker, enqueue_enrichment_jobs


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description="Enqueue & run robots.txt-compliant Phase 2 website enrichment worker."
    )
    parser.add_argument("--city", default="Hyderabad", help="Target city (default: Hyderabad)")
    parser.add_argument(
        "--categories",
        nargs="*",
        default=None,
        help="Optional canonical categories filter (e.g. cafe gym)",
    )
    parser.add_argument("--limit", type=int, default=50, help="Max websites to enqueue/process (default: 50)")
    parser.add_argument("--worker-id", default="enrichment-worker-1", help="Worker lock identifier")
    parser.add_argument(
        "--allow-duplicate-domains",
        action="store_true",
        help="Allow multiple businesses sharing the same website domain in one batch",
    )
    parser.add_argument("--enqueue-only", action="store_true", help="Only enqueue jobs without running worker")
    parser.add_argument("--worker-only", action="store_true", help="Only process already-queued jobs")
    parser.add_argument("--json-report", action="store_true", help="Print JSON report")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    init_db()
    session = SessionLocal()
    try:
        enqueued = 0
        if not args.worker_only:
            enqueued = enqueue_enrichment_jobs(
                session,
                city=args.city,
                categories=args.categories,
                limit=args.limit,
                distinct_domains=not args.allow_duplicate_domains,
            )

        if args.enqueue_only:
            print(f"Enqueued {enqueued} enrichment jobs for {args.city}.")
            return 0

        report = EnrichmentWorker().run_batch(
            session,
            city=args.city,
            worker_id=args.worker_id,
            max_jobs=args.limit,
        )
        report.jobs_enqueued = enqueued
    finally:
        session.close()

    if args.json_report:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(report.format_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
