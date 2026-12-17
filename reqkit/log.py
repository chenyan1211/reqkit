"""Structured JSON-lines logging for HTTP requests."""

from __future__ import annotations

import json
import sys
import time
from typing import Optional, TextIO


class RequestLogger:
    """Emit one JSON object per request to ``stream`` (stderr by default).

    The output is machine-parseable, so you can pipe it into jq, Loki, or any
    log aggregator without writing a custom parser.
    """

    def __init__(self, stream: Optional[TextIO] = None) -> None:
        self.stream = stream if stream is not None else sys.stderr

    def log(
        self,
        method: str,
        url: str,
        attempt: int,
        status: Optional[int],
        elapsed_seconds: float,
        error: Optional[str] = None,
    ) -> None:
        record = {
            "ts": round(time.time(), 3),
            "method": method,
            "url": url,
            "attempt": attempt,
            "status": status,
            "elapsed_ms": round(elapsed_seconds * 1000, 2),
        }
        if error:
            record["error"] = error
        self.stream.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.stream.flush()
