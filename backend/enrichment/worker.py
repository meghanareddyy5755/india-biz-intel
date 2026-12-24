import logging
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db.models import BackgroundJob, Business
from backend.enrichment.fetcher import PoliteWebsiteFetcher
from backend.queue.postgres_queue import PostgresJobQueue
from backend.services.normalization import is_aggregator_domain
from backend.services.suppression import SuppressionService

logger = logging.getLogger(__name__)

ENRICHMENT_QUEUE = "website_enrichment"
ENRICHMENT_JOB_TYPE = "enrich_business_website"
ENRICHMENT_SOURCE_NAME = "website_enrichment"


@dataclass(slots=True)
class EnrichmentReport:
    city: str
    jobs_enqueued: int = 0
    jobs_processed: int = 0
    websites_checked: int = 0
    robots_skipped: int = 0
    aggregator_skipped: int = 0
    suppressed_skipped: int = 0
    new_whatsapp_found: int = 0
    new_emails_found: int = 0
    new_phones_found: int = 0
    businesses_verified: int = 0
    failures: int = 0
    failure_breakdown: dict[str, int] = field(default_factory=dict)
    sample_discoveries: list[dict[str, str]] = field(default_factory=list)

    @property
    def failure_rate_pct(self) -> float:
        attempts = self.websites_checked + self.failures
        return round(100.0 * self.failures / attempts, 1) if attempts else 0.0

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["failure_rate_pct"] = self.failure_rate_pct
        return data

    def format_text(self) -> str:
        lines = [
            "=" * 68,
            f"PHASE 2 ENRICHMENT REPORT — {self.city}",
            "=" * 68,
            f"Jobs enqueued                 : {self.jobs_enqueued}",
            f"Jobs processed                : {self.jobs_processed}",
            f"Websites checked (HTTP 2xx)   : {self.websites_checked}",
            f"Skipped (robots.txt)          : {self.robots_skipped}",
            f"Skipped (aggregator domain)   : {self.aggregator_skipped}",
            f"Skipped (suppressed list)     : {self.suppressed_skipped}",
            "-" * 68,
            f"New WhatsApp links found      : {self.new_whatsapp_found}",
            f"New business emails found     : {self.new_emails_found}",
            f"New business phones found     : {self.new_phones_found}",
            f"Businesses contact-verified   : {self.businesses_verified}",
            "-" * 68,
            f"Failures                      : {self.failures} ({self.failure_rate_pct}%)",
        ]
        if self.failure_breakdown:
            lines.append(f"Failure breakdown             : {self.failure_breakdown}")
        if self.sample_discoveries:
            lines.append("-" * 68)
            lines.append("Sample provenance-backed discoveries:")
            for item in self.sample_discoveries[:12]:
                lines.append(
                    f"  • {item['business_name']} | {item['field']}={item['value']} | source_url={item['source_url']}"
                )
        lines.append("=" * 68)
        return "\n".join(lines)


def enqueue_enrichment_jobs(
    session: Session,
    *,
    city: str = "Hyderabad",
    categories: list[str] | None = None,
    limit: int = 50,
    distinct_domains: bool = True,
) -> int:
    """Enqueue active businesses with non-aggregator websites onto `website_enrichment`."""
    settings = get_settings()
    max_attempts = settings.enrichment_max_retries + 1

    # Skip businesses already queued/running on this queue
    existing_jobs = session.execute(
        select(BackgroundJob.payload).where(
            BackgroundJob.queue_name == ENRICHMENT_QUEUE,
            BackgroundJob.status.in_(("pending", "running")),
        )
    ).scalars().all()
    queued_biz_ids: set[int] = {
        int(p["business_id"])
        for p in existing_jobs
        if isinstance(p, dict) and p.get("business_id") is not None
    }

    stmt = select(Business).where(
        func.lower(Business.city) == city.strip().lower(),
        Business.is_suppressed.is_(False),
        Business.website_url.is_not(None),
        Business.website_url != "",
    )
    if categories:
        clean_cats = [c.strip().lower() for c in categories if c.strip()]
        stmt = stmt.where(func.lower(Business.category).in_(clean_cats))

    rows = list(session.execute(stmt.order_by(Business.id.asc())).scalars().all())
    # Prioritize records missing WhatsApp / email / phone
    rows.sort(
        key=lambda b: (
            0 if not b.whatsapp_e164 else 1,
            0 if not b.email else 1,
            0 if not b.phone_e164 else 1,
            b.id,
        )
    )

    suppression = SuppressionService.get_active_rule_sets(session)
    queue = PostgresJobQueue(session)
    seen_domains: set[str] = set()
    enqueued = 0

    for biz in rows:
        if enqueued >= limit:
            break
        if int(biz.id) in queued_biz_ids:
            continue
        if suppression.matches_business(biz):
            continue
        if is_aggregator_domain(biz.website_domain):
            continue

        domain_key = (biz.website_domain or "").lower().removeprefix("www.")
        if distinct_domains and domain_key:
            if domain_key in seen_domains:
                continue
            seen_domains.add(domain_key)

        queue.enqueue(
            ENRICHMENT_JOB_TYPE,
            {"business_id": int(biz.id), "website_url": biz.website_url},
            queue_name=ENRICHMENT_QUEUE,
            priority=100,
            max_attempts=max_attempts,
        )
        enqueued += 1

    return enqueued


class EnrichmentWorker:
    """Consumes `website_enrichment` jobs with robots.txt compliance & strict provenance."""

    def __init__(self, fetcher: PoliteWebsiteFetcher | None = None) -> None:
        self._external_fetcher = fetcher

    def run_batch(
        self,
        session: Session,
        *,
        city: str = "Hyderabad",
        worker_id: str = "enrichment-worker-1",
        max_jobs: int = 50,
    ) -> EnrichmentReport:
        report = EnrichmentReport(city=city)
        queue = PostgresJobQueue(session)
        failure_counts: Counter[str] = Counter()

        owns_fetcher = self._external_fetcher is None
        fetcher = self._external_fetcher or PoliteWebsiteFetcher()

        try:
            for _ in range(max_jobs):
                job = queue.claim_next(worker_id=worker_id, queue_name=ENRICHMENT_QUEUE)
                if job is None:
                    break

                report.jobs_processed += 1
                biz_id = job.payload.get("business_id")
                biz = session.get(Business, int(biz_id)) if biz_id is not None else None
                if biz is None or biz.is_suppressed:
                    report.suppressed_skipped += 1
                    queue.complete(job.id)
                    continue

                # Defense-in-depth suppression check immediately before HTTP fetch
                rules = SuppressionService.get_active_rule_sets(session)
                if rules.matches_business(biz):
                    report.suppressed_skipped += 1
                    queue.complete(job.id)
                    continue

                target_url = biz.website_url or str(job.payload.get("website_url") or "")
                if not target_url:
                    queue.complete(job.id)
                    continue

                result = fetcher.enrich_website(target_url)
                now = result.checked_at or datetime.now(timezone.utc)

                if result.status == "skipped_aggregator":
                    report.aggregator_skipped += 1
                    queue.complete(job.id)
                    continue

                if result.status == "robots_disallowed":
                    report.robots_skipped += 1
                    biz.website_last_checked_at = now
                    session.commit()
                    queue.complete(job.id)
                    continue

                if result.status == "failed":
                    report.failures += 1
                    err_key = result.error_type or "unknown_error"
                    failure_counts[err_key] += 1
                    biz.website_last_checked_at = now
                    session.commit()
                    queue.fail(
                        job.id,
                        f"{err_key}: {result.error_message or ''}".strip(),
                        retry_delay_seconds=30 * max(1, job.attempts),
                        permanent=not result.retryable,
                    )
                    continue

                # status == "ok": persist discovered business contacts non-destructively
                report.websites_checked += 1
                biz.website_last_checked_at = now
                found_any_new = False

                if not biz.whatsapp_e164 and result.whatsapp_e164:
                    biz.whatsapp_e164 = result.whatsapp_e164
                    biz.whatsapp_source = ENRICHMENT_SOURCE_NAME
                    biz.whatsapp_source_url = result.whatsapp_source_url
                    biz.whatsapp_last_checked_at = now
                    report.new_whatsapp_found += 1
                    found_any_new = True
                    report.sample_discoveries.append(
                        {
                            "business_name": biz.business_name,
                            "field": "whatsapp",
                            "value": result.whatsapp_e164,
                            "source_url": result.whatsapp_source_url or "",
                        }
                    )

                if not biz.email and result.email:
                    biz.email = result.email
                    biz.email_source = ENRICHMENT_SOURCE_NAME
                    biz.email_source_url = result.email_source_url
                    biz.email_last_checked_at = now
                    report.new_emails_found += 1
                    found_any_new = True
                    report.sample_discoveries.append(
                        {
                            "business_name": biz.business_name,
                            "field": "email",
                            "value": result.email,
                            "source_url": result.email_source_url or "",
                        }
                    )

                if not biz.phone_e164 and result.phone_e164:
                    biz.phone_e164 = result.phone_e164
                    biz.phone_source = ENRICHMENT_SOURCE_NAME
                    biz.phone_source_url = result.phone_source_url
                    biz.phone_last_checked_at = now
                    report.new_phones_found += 1
                    found_any_new = True
                    report.sample_discoveries.append(
                        {
                            "business_name": biz.business_name,
                            "field": "phone",
                            "value": result.phone_e164,
                            "source_url": result.phone_source_url or "",
                        }
                    )

                confirmed_existing_phone = bool(
                    biz.phone_e164 and result.phone_e164 and biz.phone_e164 == result.phone_e164
                )
                if found_any_new or confirmed_existing_phone:
                    if not biz.is_contact_verified:
                        report.businesses_verified += 1
                    biz.is_contact_verified = True
                    biz.last_verified_at = now

                session.commit()
                queue.complete(job.id)
        finally:
            if owns_fetcher:
                fetcher.close()

        report.failure_breakdown = dict(failure_counts)
        return report
