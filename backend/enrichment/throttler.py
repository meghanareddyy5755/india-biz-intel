import time
from collections.abc import Callable


class DomainThrottler:
    """Polite per-domain rate limiter honoring both minimum delay and Crawl-delay."""

    def __init__(
        self,
        min_delay_seconds: float = 1.5,
        *,
        clock_fn: Callable[[], float] = time.monotonic,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.min_delay_seconds = max(0.0, float(min_delay_seconds))
        self._clock = clock_fn
        self._sleep = sleep_fn
        self._last_request: dict[str, float] = {}

    def wait(self, domain: str, *, crawl_delay: float | None = None) -> float:
        """Sleep if needed so requests to `domain` stay politely spaced.

        Returns the number of seconds slept.
        """
        key = domain.lower().removeprefix("www.")
        required_gap = max(self.min_delay_seconds, float(crawl_delay or 0.0))
        now = self._clock()
        last = self._last_request.get(key)
        slept = 0.0

        if last is not None and required_gap > 0.0:
            elapsed = now - last
            remaining = required_gap - elapsed
            if remaining > 0.0:
                self._sleep(remaining)
                slept = remaining
                now = self._clock()

        self._last_request[key] = now
        return slept
