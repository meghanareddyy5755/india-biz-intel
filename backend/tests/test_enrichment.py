import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import BackgroundJob, Business
from backend.enrichment.extractor import discover_contact_urls, extract_contacts_from_html
from backend.enrichment.fetcher import PoliteWebsiteFetcher
from backend.enrichment.robots import RobotsChecker, RobotsFetchError
from backend.enrichment.throttler import DomainThrottler
from backend.enrichment.worker import (
    ENRICHMENT_QUEUE,
    EnrichmentWorker,
    enqueue_enrichment_jobs,
)
from backend.services.normalization import extract_locality
from backend.services.renormalize import renormalize_localities
from backend.services.suppression import SuppressionService


def test_hyderabad_pin_to_locality_fallback_and_renormalize(db_session: Session) -> None:
    expected = {
        "500075": "Kokapet",
        "500081": "Madhapur",
        "500032": "Gachibowli",
        "500033": "Jubilee Hills",
        "500034": "Banjara Hills",
        "500084": "Kondapur",
        "500072": "Kukatpally",
        "500089": "Manikonda",
    }
    for pin, area in expected.items():
        assert extract_locality(None, None, "Hyderabad", pin_code=pin) == area
        assert extract_locality("Hyderabad", None, "Hyderabad", pin_code=pin) == area

    # Priority order: explicit sub-locality > address keyword > PIN fallback
    assert extract_locality("Narsingi", "Kokapet Rd", "Hyderabad", pin_code="500081") == "Narsingi"
    assert extract_locality(None, "Near Jubilee Hills Checkpost", "Hyderabad", pin_code="500081") == "Jubilee Hills"

    db_session.add_all(
        [
            Business(
                business_name="PIN Test Cafe",
                normalized_name="pin test cafe",
                category="cafe",
                locality=None,
                city="Hyderabad",
                state="Telangana",
                pin_code="500075",
                primary_source="overture_maps",
                source_license="CDLA-Permissive-2.0",
                attribution_text="Overture Maps Foundation",
            ),
            Business(
                business_name="Existing Loc Gym",
                normalized_name="existing loc gym",
                category="gym",
                locality="Nallagandla",
                city="Hyderabad",
                state="Telangana",
                pin_code="500019",
                primary_source="overture_maps",
                source_license="CDLA-Permissive-2.0",
                attribution_text="Overture Maps Foundation",
            ),
        ]
    )
    db_session.commit()

    report = renormalize_localities(db_session, city="Hyderabad")
    assert report.before_with_locality == 1
    assert report.after_with_locality == 2
    assert report.localities_updated == 1
    assert report.kokapet_count == 1


def test_robots_checker_compliance() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if host == "disallow-all.test":
            return httpx.Response(200, text="User-agent: *\nDisallow: /\n")
        if host == "disallow-contact.test":
            return httpx.Response(200, text="User-agent: *\nDisallow: /contact\nCrawl-delay: 4\n")
        if host == "no-robots.test":
            return httpx.Response(404, text="Not found")
        if host == "forbidden.test":
            return httpx.Response(403, text="Forbidden")
        if host == "broken.test":
            return httpx.Response(503, text="Unavailable")
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        checker = RobotsChecker(client, "IndiaBizIntelBot/0.2")
        assert checker.check("https://disallow-all.test/").allowed is False

        c_home = checker.check("https://disallow-contact.test/")
        assert c_home.allowed is True
        assert c_home.crawl_delay == 4.0
        assert checker.check("https://disallow-contact.test/contact").allowed is False

        assert checker.check("https://no-robots.test/").allowed is True
        assert checker.check("https://forbidden.test/").allowed is False

        with pytest.raises(RobotsFetchError):
            checker.check("https://broken.test/")


def test_domain_throttler_spaces_same_domain_only() -> None:
    now = [100.0]
    slept: list[float] = []

    def fake_clock() -> float:
        return now[0]

    def fake_sleep(dt: float) -> None:
        slept.append(dt)
        now[0] += dt

    throttler = DomainThrottler(min_delay_seconds=1.5, clock_fn=fake_clock, sleep_fn=fake_sleep)
    assert throttler.wait("cafe.test") == 0.0
    assert throttler.wait("other.test") == 0.0  # different domain: no sleep
    assert throttler.wait("cafe.test") == pytest.approx(1.5)
    assert throttler.wait("cafe.test", crawl_delay=5.0) == pytest.approx(5.0)
    assert slept == [pytest.approx(1.5), pytest.approx(5.0)]


def test_html_extractor_precision_and_no_fabrication() -> None:
    html = """
    <html>
      <head>
        <script>var ts = 1735048123; var pixel = "9876543210"; var e = "bad@sentry.io";</script>
        <script type="application/ld+json">
          {"@type": "CafeOrCoffeeShop", "telephone": "+91 40 2345 6789", "email": "hello@roast.in"}
        </script>
      </head>
      <body>
        <a href="/contact-us">Contact Us</a>
        <a href="https://wa.me/919848012345?text=Hi">WhatsApp</a>
        <a href="mailto:noreply@roast.in">No Reply</a>
        <a href="mailto:info@roast.in">Email</a>
        <img src="icon@2x.png" />
        <p>Support: bookings@example.com</p>
        <p>Call us: 040-23456789</p>
      </body>
    </html>
    """
    extracted = extract_contacts_from_html(html, "https://roast.in/")
    assert extracted.whatsapp_numbers == ["+919848012345"]
    assert "hello@roast.in" in extracted.emails
    assert "info@roast.in" in extracted.emails
    assert all("noreply" not in e for e in extracted.emails)
    assert all("sentry.io" not in e for e in extracted.emails)
    assert all("example.com" not in e for e in extracted.emails)
    assert all("icon@2x.png" not in e for e in extracted.emails)
    assert "+914023456789" in extracted.phones
    # Script pixel ID must NOT be extracted
    assert "+919876543210" not in extracted.phones

    contact_urls = discover_contact_urls(extracted.links, "https://roast.in/", max_urls=2)
    assert contact_urls == ["https://roast.in/contact-us"]

    # Plain phone without wa.me MUST NOT fabricate WhatsApp
    plain_html = '<html><body><a href="tel:+919848077777">Call</a></body></html>'
    plain = extract_contacts_from_html(plain_html, "https://plain.in/")
    assert plain.phones == ["+919848077777"]
    assert plain.whatsapp_numbers == []


def test_enrichment_worker_queue_provenance_robots_retry_and_suppression(
    db_session: Session,
) -> None:
    requested_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_paths.append(f"{request.url.host}{request.url.path}")
        host = request.url.host
        path = request.url.path

        if host == "cafe.test":
            if path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nAllow: /\n")
            if path == "/":
                return httpx.Response(
                    200,
                    headers={"content-type": "text/html"},
                    text='<html><body><h1>Cafe</h1><a href="/contact">Contact</a></body></html>',
                )
            if path == "/contact":
                return httpx.Response(
                    200,
                    headers={"content-type": "text/html"},
                    text=(
                        '<html><body>'
                        '<a href="https://api.whatsapp.com/send?phone=919848011223">WA</a>'
                        '<a href="mailto:team@cafe.test">Mail</a>'
                        '<a href="tel:+919848011224">Tel</a>'
                        '</body></html>'
                    ),
                )

        if host == "blocked.test":
            if path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nDisallow: /\n")
            raise AssertionError("Homepage must never be fetched when disallowed by robots.txt")

        if host == "flaky.test":
            if path == "/robots.txt":
                return httpx.Response(404)
            return httpx.Response(503, text="Service Unavailable")

        if host == "gone.test":
            if path == "/robots.txt":
                return httpx.Response(404)
            return httpx.Response(404, text="Not Found")

        if host == "suppressed.test":
            raise AssertionError("Suppressed business must never be fetched")

        return httpx.Response(404)

    def _mk_biz(name: str, url: str, domain: str) -> Business:
        return Business(
            business_name=name,
            normalized_name=name.lower(),
            category="cafe",
            locality="Kokapet",
            city="Hyderabad",
            state="Telangana",
            website_url=url,
            website_domain=domain,
            primary_source="overture_maps",
            source_license="CDLA-Permissive-2.0",
            attribution_text="Overture Maps Foundation",
        )

    b_ok = _mk_biz("Cafe Test", "https://cafe.test", "cafe.test")
    b_robots = _mk_biz("Blocked Test", "https://blocked.test", "blocked.test")
    b_flaky = _mk_biz("Flaky Test", "https://flaky.test", "flaky.test")
    b_gone = _mk_biz("Gone Test", "https://gone.test", "gone.test")
    b_supp = _mk_biz("Suppressed Test", "https://suppressed.test", "suppressed.test")
    b_agg = _mk_biz("Pinterest Pin", "https://pinterest.com/cafe", "pinterest.com")
    db_session.add_all([b_ok, b_robots, b_flaky, b_gone, b_supp, b_agg])
    db_session.commit()

    # Add suppression rule for b_supp
    SuppressionService.add_rule(
        db_session,
        match_type="website_domain",
        match_value="suppressed.test",
        reason="Opt-out",
    )
    db_session.commit()

    # Aggregator + suppressed are NOT enqueued
    enqueued = enqueue_enrichment_jobs(db_session, city="Hyderabad", limit=20)
    assert enqueued == 4

    throttler = DomainThrottler(min_delay_seconds=0.0)
    with PoliteWebsiteFetcher(
        transport=httpx.MockTransport(handler),
        throttler=throttler,
        allow_private_hosts=True,
    ) as fetcher:
        report = EnrichmentWorker(fetcher=fetcher).run_batch(
            db_session, city="Hyderabad", max_jobs=20
        )

    assert report.websites_checked == 1
    assert report.robots_skipped == 1
    assert report.new_whatsapp_found == 1
    assert report.new_emails_found == 1
    assert report.new_phones_found == 1
    assert report.businesses_verified == 1
    assert report.failures == 2

    db_session.refresh(b_ok)
    assert b_ok.whatsapp_e164 == "+919848011223"
    assert b_ok.whatsapp_source == "website_enrichment"
    assert b_ok.whatsapp_source_url == "https://cafe.test/contact"
    assert b_ok.whatsapp_last_checked_at is not None
    assert b_ok.email == "team@cafe.test"
    assert b_ok.email_source_url == "https://cafe.test/contact"
    assert b_ok.phone_e164 == "+919848011224"
    assert b_ok.is_contact_verified is True

    # blocked.test homepage never requested
    assert "blocked.test/" not in requested_paths
    # suppressed.test never requested
    assert all(not p.startswith("suppressed.test") for p in requested_paths)

    # Check queue retry vs dead states
    jobs = {
        int(j.payload["business_id"]): j
        for j in db_session.execute(
            select(BackgroundJob).where(BackgroundJob.queue_name == ENRICHMENT_QUEUE)
        ).scalars().all()
    }
    assert jobs[b_ok.id].status == "completed"
    assert jobs[b_robots.id].status == "completed"
    assert jobs[b_flaky.id].status == "pending"  # transient 503 scheduled for retry
    assert jobs[b_flaky.id].attempts == 1
    assert jobs[b_gone.id].status == "dead"  # permanent 404 marked dead immediately
