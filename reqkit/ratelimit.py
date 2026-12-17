"""Thread-safe token-bucket rate limiter.

No third-party dependencies. Suitable for throttling outbound HTTP calls so
you stay within a provider's requests-per-second quota.
"""

from __future__ import annotations

import threading
import time


class RateLimiter:
    """Token bucket limiter.

    ``rate`` is tokens (requests) replenished per second; ``capacity`` is the
    maximum burst size. ``acquire`` blocks until a token is available or the
    optional ``timeout`` elapses (returns ``False`` on timeout).
    """

    def __init__(self, rate: float, capacity: float | None = None) -> None:
        if rate <= 0:
            raise ValueError("rate must be > 0")
        self.rate = float(rate)
        self.capacity = float(capacity) if capacity is not None else self.rate
        if self.capacity <= 0:
            raise ValueError("capacity must be > 0")
        self._tokens = self.capacity
        self._updated = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self, tokens: float = 1.0, timeout: float | None = None) -> bool:
        if tokens <= 0 or tokens > self.capacity:
            raise ValueError("tokens must be in (0, capacity]")
        deadline = None if timeout is None else time.monotonic() + timeout

        while True:
            with self._lock:
                now = time.monotonic()
                elapsed = now - self._updated
                self._tokens = min(self.capacity, self._tokens + elapsed * self.rate)
                self._updated = now
                if self._tokens >= tokens:
                    self._tokens -= tokens
                    return True
                wait = (tokens - self._tokens) / self.rate

            if deadline is not None and time.monotonic() + wait > deadline:
                return False
            time.sleep(min(wait, 0.05))
