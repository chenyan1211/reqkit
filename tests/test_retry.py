"""Unit tests for the retry policy and client, using a fake session."""

from __future__ import annotations

import time
import unittest

import requests

from reqkit.client import Client, RetryError, RetryPolicy


class FakeResponse:
    def __init__(self, status: int, headers=None):
        self.status_code = status
        self.headers = headers or {}
        self.ok = 200 <= status < 400


class FakeSession:
    """Returns a scripted sequence of responses/exceptions."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0
        self.headers = {}

    def request(self, method, url, **kwargs):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        if outcome == "connection":
            raise requests.ConnectionError("boom")
        return outcome

    def update(self, mapping):
        self.headers.update(mapping)

    def close(self):
        pass


class RetryPolicyTests(unittest.TestCase):
    def test_retry_after_takes_precedence(self):
        policy = RetryPolicy(max_delay=100, base_delay=0.01)
        self.assertAlmostEqual(policy.delay_for(1, retry_after=3.0), 3.0)

    def test_retry_after_is_capped(self):
        policy = RetryPolicy(max_delay=5)
        self.assertEqual(policy.delay_for(1, retry_after=999), 5)

    def test_exponential_growth(self):
        policy = RetryPolicy(base_delay=1, backoff_factor=2, jitter=0, max_delay=1000)
        self.assertAlmostEqual(policy.delay_for(1), 1)
        self.assertAlmostEqual(policy.delay_for(2), 2)
        self.assertAlmostEqual(policy.delay_for(3), 4)

    def test_invalid_attempts(self):
        with self.assertRaises(ValueError):
            RetryPolicy(max_attempts=0)

    def test_parse_retry_after_seconds(self):
        parse = Client._parse_retry_after
        self.assertEqual(parse("120"), 120.0)
        self.assertEqual(parse("0"), 0.0)
        self.assertEqual(parse("-5"), 0.0)

    def test_parse_retry_after_http_date(self):
        parse = Client._parse_retry_after
        # Far-future date yields a positive delay; malformed yields None.
        self.assertGreater(parse("Wed, 21 Oct 2099 07:28:00 GMT"), 0)
        self.assertIsNone(parse("not a date"))
        self.assertIsNone(parse(None))


class ClientTests(unittest.TestCase):
    def test_returns_immediately_on_success(self):
        session = FakeSession([FakeResponse(200)])
        client = Client(session=session, retry=RetryPolicy(base_delay=0))
        resp = client.get("http://example.com")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(session.calls, 1)

    def test_retries_on_503_then_succeeds(self):
        session = FakeSession([FakeResponse(503), FakeResponse(200)])
        client = Client(session=session, retry=RetryPolicy(base_delay=0))
        resp = client.get("http://example.com")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(session.calls, 2)

    def test_gives_up_after_max_attempts(self):
        session = FakeSession([FakeResponse(503)] * 3)
        client = Client(session=session,
                        retry=RetryPolicy(max_attempts=3, base_delay=0))
        try:
            client.get("https://example.com")
        except Exception as exc:
            self.assertIn("failed after 3 attempts", str(exc))
        else:
            self.fail("expected RetryError")
        self.assertEqual(session.calls, 3)

    def test_no_retry_on_404(self):
        session = FakeSession([FakeResponse(404), FakeResponse(200)])
        client = Client(session=session, retry=RetryPolicy(base_delay=0))
        resp = client.get("https://example.com")
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(session.calls, 1)

    def test_head_and_options_helpers(self):
        session = FakeSession([FakeResponse(200), FakeResponse(204)])
        client = Client(session=session, retry=RetryPolicy(base_delay=0))
        self.assertEqual(client.head("http://example.com").status_code, 200)
        self.assertEqual(client.options("http://example.com").status_code, 204)
        self.assertEqual(session.calls, 2)

    def test_retries_on_connection_error(self):
        session = FakeSession([
            requests.ConnectionError("boom"),
            requests.ConnectionError("boom"),
            FakeResponse(200),
        ])
        client = Client(session=session, retry=RetryPolicy(max_attempts=3, base_delay=0))
        resp = client.get("https://example.com")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(session.calls, 3)


if __name__ == "__main__":
    import unittest

    unittest.main()
