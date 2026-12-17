"""reqkit - resilient HTTP client toolkit.

Public API::

    from reqkit import Client, RetryPolicy, RateLimiter, RequestLogger
"""

from .client import Client, RetryError, RetryPolicy
from .log import RequestLogger
from .ratelimit import RateLimiter

__version__ = "0.1.0"
__all__ = [
    "Client",
    "RetryError",
    "RetryPolicy",
    "RateLimiter",
    "RequestLogger",
    "__version__",
]
