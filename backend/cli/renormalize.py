import argparse
import json

from backend.db.session import SessionLocal, init_db
from backend.services.renormalize import renormalize_localities


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Re-normalize states (PIN prefix), localities, and PIN codes on existing business records."
    )
    parser.add_argument("--city", default="Hyderabad", help="City to re-normalize (default: Hyderabad)")
    parser.add_argument(
        "--all",
        action="store_true",
        help="Re-normalize all active businesses across every state and city",
    )
    parser.add_argument("--json-report", action="store_true", help="Output JSON report")
    args = parser.parse_args(argv)

    init_db()
    session = SessionLocal()
    try:
        target_city = None if args.all else args.city
        report = renormalize_localities(session, city=target_city)
    finally:
        session.close()

    if args.json_report:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(report.format_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
