import ipaddress
import logging
import socket
from dataclasses import dataclass, field
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from backend.config import get_settings
from backend.enrichment.extractor import discover_contact_urls, extract_contacts_from_html
from backend.enrichment.robots import RobotsChecker, RobotsFetchError
from backend.enrichment.throttler import DomainThrottler
from backend.services.normalization import is_aggregator_domain, normalize_website

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class WebsiteEnrichmentResult:
    status: str  # ok | robots_disallowed | skipped_aggregator | failed
    requested_url: str
    final_homepage_url: str | None = None
    pages_fetched: list[str] = field(default_factory=list)
    whatsapp_e164: str | None = None
    whatsapp_source_url: str | None = None
    email: str | None = None
    email_source_url: str | None = None
    phone_e164: str | None = None
    phone_source_url: str | None = None
    error_type: str | None = None
    error_message: str | None = None
    retryable: bool = False
    checked_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


def _is_public_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_public_url(url: str) -> tuple[bool, str | None]:
    """Basic SSRF protection: ensure URL resolves only to public HTTP(S) hosts."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False, "invalid_url"

    host = parsed.hostname.strip().lower()
    if host in ("localhost", "127.0.0.1", "0.0.0.0", "::1"):
        return False, "private_host"

    try:
        ipaddress.ip_address(host)
        if not _is_public_ip(host):
            return False, "private_host"
        return True, None
    except ValueError:
        pass

    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        return False, f"dns_error:{exc}"

    if not infos:
        return False, "dns_error:no_records"

    for info in infos:
        addr = info[4][0]
        try:
            if not _is_public_ip(addr):
                return False, "private_host"
        except ValueError:
            continue
    return True, None


class PoliteWebsiteFetcher:
    """robots.txt-compliant, domain-throttled HTML fetcher for homepage + /contact pages."""

    def __init__(
        self,
        *,
        user_agent: str | None = None,
        min_delay_seconds: float | None = None,
        max_crawl_delay_seconds: float | None = None,
        connect_timeout_seconds: float | None = None,
        read_timeout_seconds: float | None = None,
        max_bytes: int | None = None,
        max_contact_pages: int | None = None,
        transport: httpx.BaseTransport | None = None,
        throttler: DomainThrottler | None = None,
        allow_private_hosts: bool = False,
    ) -> None:
        settings = get_settings()
        self.user_agent = user_agent or settings.enrichment_user_agent
        self.max_crawl_delay_seconds = (
            max_crawl_delay_seconds
            if max_crawl_delay_seconds is not None
            else settings.enrichment_max_crawl_delay_seconds
        )
        self.max_bytes = max_bytes if max_bytes is not None else settings.enrichment_max_bytes
        self.max_contact_pages = (
            max_contact_pages
            if max_contact_pages is not None
            else settings.enrichment_max_contact_pages
        )
        self.allow_private_hosts = allow_private_hosts

        timeout = httpx.Timeout(
            connect=connect_timeout_seconds or settings.enrichment_connect_timeout_seconds,
            read=read_timeout_seconds or settings.enrichment_read_timeout_seconds,
            write=5.0,
            pool=5.0,
        )
        self.client = httpx.Client(
            timeout=timeout,
            transport=transport,
            follow_redirects=True,
            max_redirects=5,
            headers={
                "User-Agent": self.user_agent,
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
                "Accept-Language": "en-IN,en;q=0.9",
            },
        )
        self.throttler = throttler or DomainThrottler(
            min_delay_seconds
            if min_delay_seconds is not None
            else settings.enrichment_min_delay_seconds
        )
        self.robots = RobotsChecker(self.client, self.user_agent)

    def close(self) -> None:
        self.client.close()

    def __enter__(self) -> "PoliteWebsiteFetcher":
        return self

    def __exit__(self, _exc_type, _exc, _tb) -> None:
        self.close()

    def _fetch_html_page(self, url: str) -> tuple[str | None, str | None, str | None, str | None, bool]:
        """Return (html, final_url, error_type, error_message, retryable)."""
        for attempt in range(2):
            try:
                with self.client.stream("GET", url) as resp:
                    status = resp.status_code
                    final_url = str(resp.url)
                    if status == 429:
                        return None, final_url, "http_429", f"HTTP 429 Too Many Requests", True
                    if status >= 500:
                        return None, final_url, "http_5xx", f"HTTP {status}", True
                    if status >= 400:
                        return None, final_url, "http_4xx", f"HTTP {status}", False

                    content_type = (resp.headers.get("content-type") or "").lower()
                    if content_type and "html" not in content_type and "xhtml" not in content_type:
                        return None, final_url, "non_html", f"Content-Type: {content_type}", False

                    chunks: list[bytes] = []
                    total = 0
                    for chunk in resp.iter_bytes():
                        if not chunk:
                            continue
                        chunks.append(chunk)
                        total += len(chunk)
                        if total >= self.max_bytes:
                            break
                    raw = b"".join(chunks)[: self.max_bytes]
                    encoding = resp.encoding or "utf-8"
                    try:
                        html = raw.decode(encoding, errors="replace")
                    except LookupError:
                        html = raw.decode("utf-8", errors="replace")

                    if not content_type and "<html" not in html.lower()[:1000]:
                        return None, final_url, "non_html", "Missing HTML content-type and tag", False

                    return html, final_url, None, None, False
            except httpx.TimeoutException as exc:
                if attempt == 0:
                    continue
                return None, url, "timeout", str(exc), True
            except httpx.ConnectError as exc:
                msg = str(exc)
                if "ssl" in msg.lower() or "certificate" in msg.lower():
                    return None, url, "ssl_error", msg, False
                if "getaddrinfo" in msg.lower() or "name or service not known" in msg.lower():
                    return None, url, "dns_error", msg, False
                return None, url, "connection_error", msg, True
            except httpx.RequestError as exc:
                msg = str(exc)
                if "ssl" in msg.lower() or "certificate" in msg.lower():
                    return None, url, "ssl_error", msg, False
                return None, url, "connection_error", msg, True

        return None, url, "connection_error", "Exhausted attempts", True

    def enrich_website(self, raw_url: str) -> WebsiteEnrichmentResult:
        now = datetime.now(timezone.utc)
        clean_url, domain = normalize_website(raw_url)
        if not clean_url or not domain:
            return WebsiteEnrichmentResult(
                status="failed",
                requested_url=raw_url,
                error_type="invalid_url",
                error_message="Malformed website URL",
                retryable=False,
                checked_at=now,
            )

        if is_aggregator_domain(domain):
            return WebsiteEnrichmentResult(
                status="skipped_aggregator",
                requested_url=clean_url,
                checked_at=now,
            )

        if not self.allow_private_hosts:
            is_ok, err = validate_public_url(clean_url)
            if not is_ok:
                err_type = "dns_error" if (err or "").startswith("dns_error") else "private_host"
                return WebsiteEnrichmentResult(
                    status="failed",
                    requested_url=clean_url,
                    error_type=err_type,
                    error_message=err,
                    retryable=False,
                    checked_at=now,
                )

        # 1. robots.txt check for homepage (NEVER bypass)
        try:
            policy = self.robots.check(clean_url)
        except RobotsFetchError as exc:
            return WebsiteEnrichmentResult(
                status="failed",
                requested_url=clean_url,
                error_type="robots_fetch_error",
                error_message=str(exc),
                retryable=exc.retryable,
                checked_at=now,
            )

        if not policy.allowed:
            return WebsiteEnrichmentResult(
                status="robots_disallowed",
                requested_url=clean_url,
                error_message=policy.reason,
                checked_at=now,
            )

        if policy.crawl_delay is not None and policy.crawl_delay > self.max_crawl_delay_seconds:
            return WebsiteEnrichmentResult(
                status="robots_disallowed",
                requested_url=clean_url,
                error_message=f"crawl_delay={policy.crawl_delay}s exceeds cap {self.max_crawl_delay_seconds}s",
                checked_at=now,
            )

        # 2. Fetch homepage politely
        self.throttler.wait(domain, crawl_delay=policy.crawl_delay)
        html, final_url, err_type, err_msg, retryable = self._fetch_html_page(clean_url)
        if html is None or final_url is None:
            return WebsiteEnrichmentResult(
                status="failed",
                requested_url=clean_url,
                final_homepage_url=final_url,
                error_type=err_type,
                error_message=err_msg,
                retryable=retryable,
                checked_at=now,
            )

        result = WebsiteEnrichmentResult(
            status="ok",
            requested_url=clean_url,
            final_homepage_url=final_url,
            pages_fetched=[final_url],
            checked_at=now,
        )

        # 3. Extract homepage contacts
        home_contacts = extract_contacts_from_html(html, final_url)
        if home_contacts.whatsapp_numbers:
            result.whatsapp_e164 = home_contacts.whatsapp_numbers[0]
            result.whatsapp_source_url = final_url
        if home_contacts.emails:
            result.email = home_contacts.emails[0]
            result.email_source_url = final_url
        if home_contacts.phones:
            result.phone_e164 = home_contacts.phones[0]
            result.phone_source_url = final_url

        # 4. Only visit /contact pages if at least one channel is still missing
        if self.max_contact_pages > 0 and not (
            result.whatsapp_e164 and result.email and result.phone_e164
        ):
            contact_urls = discover_contact_urls(
                home_contacts.links, final_url, max_urls=self.max_contact_pages
            )
            for c_url in contact_urls:
                if result.whatsapp_e164 and result.email and result.phone_e164:
                    break
                try:
                    c_policy = self.robots.check(c_url)
                except RobotsFetchError:
                    continue
                if not c_policy.allowed:
                    continue

                self.throttler.wait(domain, crawl_delay=c_policy.crawl_delay or policy.crawl_delay)
                c_html, c_final, _c_err_type, _c_err_msg, _c_retry = self._fetch_html_page(c_url)
                if c_html is None or c_final is None:
                    continue

                result.pages_fetched.append(c_final)
                c_contacts = extract_contacts_from_html(c_html, c_final)
                if not result.whatsapp_e164 and c_contacts.whatsapp_numbers:
                    result.whatsapp_e164 = c_contacts.whatsapp_numbers[0]
                    result.whatsapp_source_url = c_final
                if not result.email and c_contacts.emails:
                    result.email = c_contacts.emails[0]
                    result.email_source_url = c_final
                if not result.phone_e164 and c_contacts.phones:
                    result.phone_e164 = c_contacts.phones[0]
                    result.phone_source_url = c_final

        return result
