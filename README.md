# reqkit

A small, dependency-light Python toolkit for calling HTTP APIs **reliably**.

If you have ever shipped code that calls a third-party API and then had to deal with
random `502`s, `429` rate limits, or a flaky network, `reqkit` packages the boring-but-
essential plumbing into one composable client:

- **Retries with exponential backoff + jitter** on transient failures (`408/425/429/5xx`)
- **Honours `Retry-After`** headers from rate-limited responses (both delta-seconds and HTTP-date forms, per RFC 7231)
- **Token-bucket rate limiting** to stay under a provider's requests-per-second quota
- **Structured JSON-lines logging** of every attempt (method, URL, status, latency)
- **Tiny CLI** for quick terminal requests
- No dependencies beyond `requests`; works on Python 3.9+

## Install

```bash
pip install -e .
```

## Quick start

```python
from reqkit import Client, RetryPolicy, RateLimiter, RequestLogger

with Client(
    timeout=(5, 30),
    retry=RetryPolicy(max_attempts=5, base_delay=0.5, max_delay=20),
    limiter=RateLimiter(rate=2),          # at most 2 requests/second
    logger=RequestLogger(),               # JSON logs to stderr
    headers={"User-Agent": "reqkit/0.1"},
) as client:
    resp = client.get("https://httpbin.org/get")
    print(resp.status_code, resp.json())
```

When retries are exhausted, a `RetryError` is raised. The last response is available
on `exc.last_response` for inspection.

The client exposes helpers for `get`, `post`, `put`, `patch`, `delete`, `head` and
`options`; all delegate to `request()` and share the same retry/rate-limit policy.

### Retry-After handling

When a response carries `Retry-After`, `reqkit` waits for the requested duration
before retrying instead of using exponential backoff:

- delta-seconds: `Retry-After: 120`
- HTTP-date: `Retry-After: Wed, 21 Oct 2015 07:28:00 GMT` (dates in the past are
  treated as zero delay)

The wait is always capped by `RetryPolicy.max_delay`. Set
`respect_retry_after=False` to ignore the header and always use backoff.

### Retry policy

```python
RetryPolicy(
    max_attempts=4,        # total attempts, including the first
    base_delay=0.5,        # initial backoff in seconds
    backoff_factor=2.0,    # exponential multiplier
    max_delay=30.0,        # backoff ceiling
    jitter=0.2,            # +/-20% randomization to avoid thundering herd
)
```

## CLI

```bash
python -m reqkit get https://httpbin.org/get
python -m reqkit post https://httpbin.org/post --data '{"hello":"world"}' --json
python -m reqkit get https://httpbin.org/status/503 --retries 5
python -m reqkit get https://httpbin.org/get --rate 2 --header 'X-Key:abc'
```

## Logging

`RequestLogger` emits one JSON object per line:

```json
{"ts": 1734410000.123, "method": "GET", "url": "https://...", "attempt": 2, "status": 503, "elapsed_ms": 812.4}
```

Pipe into `jq` or your log collector of choice.

## Testing

```bash
python -m pytest -q
```

## License

MIT — see [LICENSE](LICENSE).
