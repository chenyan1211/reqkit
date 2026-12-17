"""Command-line interface for reqkit.

Usage::

    python -m reqkit get https://httpbin.org/get
    python -m reqkit post https://httpbin.org/post --data '{"a":1}'
    python -m reqkit get https://httpbin.org/status/503 --retries 5
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Optional, Sequence

import requests

from .client import Client, RetryError, RetryPolicy
from .ratelimit import RateLimiter


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="reqkit",
        description="A resilient HTTP client with retries and rate limiting.",
    )
    parser.add_argument("--retries", type=int, default=4, help="max attempts (default: 4)")
    parser.add_argument("--rate", type=float, default=None, help="max requests/second")
    parser.add_argument("--timeout", type=float, default=30, help="per-request timeout seconds")
    parser.add_argument("--header", action="append", default=[], metavar="K:V",
                        help="request header, repeatable")
    parser.add_argument("--json", action="store_true", help="pretty-print JSON body if possible")
    sub = parser.add_subparsers(dest="method", required=True)
    for method in ("get", "post", "put", "patch", "delete"):
        sp = sub.add_parser(method)
        sp.add_argument("url")
        sp.add_argument("--data", default=None, help="JSON string as request body")
    return parser


def _parse_headers(pairs: Sequence[str]) -> dict:
    headers = {}
    for item in pairs:
        if ":" not in item:
            raise ValueError(f"header must be K:V, got {item!r}")
        key, value = item.split(":", 1)
        headers[key.strip()] = value.strip()
    return headers


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        headers = _parse_headers(args.header)
        kwargs = {}
        if args.data is not None:
            try:
                kwargs["json"] = json.loads(args.data)
            except json.JSONDecodeError:
                kwargs["data"] = args.data

        limiter = RateLimiter(args.rate) if args.rate else None
        with Client(
            timeout=(5, args.timeout),
            retry=RetryPolicy(max_attempts=args.retries),
            limiter=limiter,
            headers=headers,
        ) as client:
            resp = client.request(args.method.upper(), args.url, **kwargs)

        print(f"HTTP {resp.status_code}")
        if args.json:
            try:
                print(json.dumps(resp.json(), ensure_ascii=False, indent=2))
            except ValueError:
                print(resp.text)
        else:
            print(resp.text)
        return 0 if resp.ok else 2
    except (RetryError, requests.RequestException, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
