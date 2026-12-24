from dataclasses import dataclass
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx


class RobotsFetchError(Exception):
    """Raised when robots.txt cannot be reliably retrieved (fail-closed, retryable)."""

    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass(slots=True)
class RobotsPolicy:
    allowed: bool
    crawl_delay: float | None = None
    reason: str = "allowed"


class RobotsChecker:
    """RFC 9309-aligned robots.txt fetcher and per-origin cache.

    Compliance guarantees:
    - HTTP 200: parsed strictly via urllib.robotparser.
    - HTTP 404 / 410: no robots.txt present -> allow.
    - HTTP 401 / 403: fail-closed -> disallow.
    - HTTP 429 / 5xx / timeout / network error: raises RobotsFetchError (never bypasses).
    """

    def __init__(
        self,
        client: httpx.Client,
        user_agent: str,
        *,
        max_bytes: int = 250_000,
    ) -> None:
        self.client = client
        self.user_agent = user_agent
        self.max_bytes = max_bytes
        self._cache: dict[str, tuple[str, RobotFileParser | None]] = {}

    @staticmethod
    def _origin(url: str) -> tuple[str, str]:
        parsed = urlparse(url)
        scheme = parsed.scheme.lower() or "https"
        return scheme, parsed.netloc.lower()

    def _load_origin(self, url: str) -> tuple[str, RobotFileParser | None]:
        scheme, netloc = self._origin(url)
        cache_key = f"{scheme}://{netloc}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        robots_url = f"{cache_key}/robots.txt"
        try:
            resp = self.client.get(
                robots_url,
                headers={"User-Agent": self.user_agent, "Accept": "text/plain,*/*"},
                follow_redirects=True,
            )
        except httpx.TimeoutException as exc:
            raise RobotsFetchError(f"robots.txt timeout for {cache_key}: {exc}", retryable=True) from exc
        except httpx.RequestError as exc:
            raise RobotsFetchError(f"robots.txt request error for {cache_key}: {exc}", retryable=True) from exc

        status = resp.status_code
        if status in (404, 410):
            entry: tuple[str, RobotFileParser | None] = ("allow_all", None)
            self._cache[cache_key] = entry
            return entry

        if status in (401, 403):
            entry = ("disallow_all", None)
            self._cache[cache_key] = entry
            return entry

        if status == 429 or status >= 500:
            raise RobotsFetchError(
                f"robots.txt HTTP {status} for {cache_key}", retryable=True
            )

        if 200 <= status < 300:
            content = resp.text[: self.max_bytes]
            parser = RobotFileParser()
            parser.set_url(robots_url)
            parser.parse(content.splitlines())
            entry = ("parsed", parser)
            self._cache[cache_key] = entry
            return entry

        # Unexpected 3xx/4xx status: fail-closed safely
        entry = ("disallow_all", None)
        self._cache[cache_key] = entry
        return entry

    def check(self, url: str) -> RobotsPolicy:
        mode, parser = self._load_origin(url)
        if mode == "allow_all":
            return RobotsPolicy(allowed=True, crawl_delay=None, reason="no_robots_txt")
        if mode == "disallow_all" or parser is None:
            return RobotsPolicy(allowed=False, crawl_delay=None, reason="robots_forbidden")

        allowed = parser.can_fetch(self.user_agent, url)
        raw_delay = parser.crawl_delay(self.user_agent)
        crawl_delay = float(raw_delay) if raw_delay is not None else None
        return RobotsPolicy(
            allowed=allowed,
            crawl_delay=crawl_delay,
            reason="allowed" if allowed else "robots_disallow",
        )
