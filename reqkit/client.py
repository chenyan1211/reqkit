"""Resilient HTTP client with retries, backoff, rate limiting and structured logs.

Built on top of ``requests``. Zero extra runtime dependencies beyond requests.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Mapping, Optional

import requests

from .log import RequestLogger
from .ratelimit import RateLimiter

DEFAULT_RETRY_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504})


@dataclass
class RetryPolicy:
    """Retry and backoff configuration.

    Uses exponential backoff with optional jitter, and honours the
    ``Retry-After`` response header when present.
    """

    max_attempts: int = 4
    base_delay: float = 0.5
    max_delay: float = 30.0
    backoff_factor: float = 2.0
    jitter: float = 0.2
    retry_status: frozenset = field(default_factory=lambda: DEFAULT_RETRY_STATUS)
    respect_retry_after: bool = True

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if self.base_delay < 0 or self.max_delay < 0:
            raise ValueError("delays must be >= 0")

    def delay_for(self, attempt: int, retry_after: Optional[float] = None) -> float:
        """Return seconds to wait before the next attempt (attempt is 1-based)."""
        if self.respect_retry_after and retry_after is not None:
            return min(max(retry_after, 0.0), self.max_delay)
        raw = self.base_delay * (self.backoff_factor ** max(attempt - 1, 0))
        raw = min(raw, self.max_delay)
        if self.jitter:
            raw *= 1 + random.uniform(-self.jitter, self.jitter)
        return max(raw, 0.0)


class RetryError(RuntimeError):
    """Raised when every retry attempt has been exhausted."""

    def __init__(self, message: str, last_response: Optional[requests.Response] = None):
        super().__init__(message)
        self.last_response = last_response


class Client:
    """A thin, composable wrapper around :class:`requests.Session`.

    Example::

        with Client(retry=RetryPolicy(max_attempts=5),
                    limiter=RateLimiter(rate=2)) as c:
            resp = c.get("https://httpbin.org/get")
            resp.raise_for_status()
    """

    def __init__(
        self,
        *,
        timeout=(5, 30),
        retry: Optional[RetryPolicy] = None,
        limiter: Optional[RateLimiter] = None,
        logger: Optional[RequestLogger] = None,
        session: Optional[requests.Session] = None,
        headers: Optional[Mapping[str, str]] = None,
    ) -> None:
        self.session = session or requests.Session()
        self.timeout = timeout
        self.retry = retry or RetryPolicy()
        self.limiter = limiter
        self.logger = logger
        if headers:
            self.session.headers.update(dict(headers))

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        kwargs.setdefault("timeout", self.timeout)
        last_exc: Optional[BaseException] = None
        last_resp: Optional[requests.Response] = None

        for attempt in range(1, self.retry.max_attempts + 1):
            if self.limiter is not None:
                self.limiter.acquire()

            started = time.monotonic()
            try:
                resp = self.session.request(method, url, **kwargs)
                elapsed = time.monotonic() - started
                last_resp = resp
                if self.logger:
                    self.logger.log(method, url, attempt, resp.status_code, elapsed)
                if resp.status_code not in self.retry.retry_status:
                    return resp
                if attempt == self.retry.max_attempts:
                    break
                retry_after = self._parse_retry_after(resp.headers.get("Retry-After"))
                delay = self.retry.delay_for(attempt, retry_after)
            except requests.RequestException as exc:
                elapsed = time.monotonic() - started
                last_exc = exc
                if self.logger:
                    self.logger.log(method, url, attempt, None, elapsed, error=str(exc))
                if attempt == self.retry.max_attempts:
                    break
                delay = self.retry.delay_for(attempt)

            time.sleep(delay)

        raise RetryError(
            f"{method} {url} failed after {self.retry.max_attempts} attempts",
            last_response=last_resp,
        ) from last_exc

    @staticmethod
    def _parse_retry_after(value: Optional[str]) -> Optional[float]:
        """Parse a ``Retry-After`` header per RFC 7231.

        Accepts either delta-seconds (``"120"``) or an HTTP-date
        (``"Wed, 21 Oct 2015 07:28:00 GMT"``). Returns seconds from now,
        clamped to zero for dates already in the past. ``None`` means the
        header was absent or malformed.
        """
        if not value:
            return None
        value = value.strip()
        try:
            return max(float(value), 0.0)
        except (TypeError, ValueError):
            pass
        try:
            when = parsedate_to_datetime(value)
            if when is None:
                return None
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            return max((when - datetime.now(timezone.utc)).total_seconds(), 0.0)
        except (TypeError, ValueError, OverflowError):
            return None

    def get(self, url: str, **kwargs: Any) -> requests.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> requests.Response:
        return self.request("POST", url, **kwargs)

    def put(self, url: str, **kwargs: Any) -> requests.Response:
        return self.request("PUT", url, **kwargs)

    def patch(self, url: str, **kwargs: Any) -> requests.Response:
        return self.request("PATCH", url, **kwargs)

    def delete(self, url: str, **kwargs: Any) -> requests.Response:
        return self.request("DELETE", url, **kwargs)

    def head(self, url: str, **kwargs: Any) -> requests.Response:
        return self.request("HEAD", url, **kwargs)

    def options(self, url: str, **kwargs: Any) -> requests.Response:
        return self.request("OPTIONS", url, **kwargs)

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> "Client":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
