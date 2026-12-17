"""Unit tests for the token-bucket rate limiter."""

from __future__ import annotations

import time
import unittest

from reqkit.ratelimit import RateLimiter


class RateLimiterTests(unittest.TestCase):
    def test_first_burst_is_immediate(self):
        limiter = RateLimiter(rate=100, capacity=5)
        start = time.monotonic()
        for _ in range(5):
            self.assertTrue(limiter.acquire())
        self.assertLess(time.monotonic() - start, 0.2)

    def test_timeout_returns_false(self):
        limiter = RateLimiter(rate=1, capacity=1)
        self.assertTrue(limiter.acquire())
        self.assertFalse(limiter.acquire(timeout=0.05))

    def test_refills_over_time(self):
        limiter = RateLimiter(rate=50, capacity=1)
        self.assertTrue(limiter.acquire())
        self.assertFalse(limiter.acquire(timeout=0.0))
        time.sleep(0.05)
        self.assertTrue(limiter.acquire(timeout=0.2))

    def test_rejects_invalid_rate(self):
        with self.assertRaises(ValueError):
            RateLimiter(rate=0)


if __name__ == "__main__":
    unittest.main()
