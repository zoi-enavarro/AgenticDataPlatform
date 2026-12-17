"""Token bucket rate limiter for SGB MCP services.

Enforces per-service and per-caller invocation thresholds (e.g., 60 RPM, burst capacity 10)
as declared in mcp.yaml.
"""

from __future__ import annotations

import threading
import time
from typing import Callable

from sgb_mcp_core.exceptions import RateLimitExceededError

__all__ = ["TokenBucketLimiter", "RateLimitExceededError"]


class _Bucket:
    __slots__ = ("tokens", "last_updated")

    def __init__(self, tokens: float, last_updated: float):
        self.tokens = tokens
        self.last_updated = last_updated


class TokenBucketLimiter:
    """Thread-safe token bucket rate limiter supporting global and per-caller keys."""

    def __init__(
        self,
        rpm: int = 60,
        burst: int = 10,
        time_func: Callable[[], float] = time.monotonic,
    ):
        if rpm <= 0:
            raise ValueError(f"rpm must be positive, got {rpm}")
        if burst <= 0:
            raise ValueError(f"burst must be positive, got {burst}")

        self.rpm = rpm
        self.burst = float(burst)
        self.fill_rate = float(rpm) / 60.0  # tokens added per second
        self.time_func = time_func
        self._lock = threading.Lock()
        self._buckets: dict[str, _Bucket] = {}

    def _get_bucket(self, key: str) -> _Bucket:
        if key not in self._buckets:
            self._buckets[key] = _Bucket(tokens=self.burst, last_updated=self.time_func())
        return self._buckets[key]

    def acquire(self, key: str | None = None, tokens: int = 1) -> bool:
        """Attempt to acquire `tokens` from the bucket.

        Returns True if tokens were successfully consumed, False if rate limit is exceeded.
        """
        bucket_key = key if key is not None else "__global__"
        now = self.time_func()

        with self._lock:
            bucket = self._get_bucket(bucket_key)
            elapsed = now - bucket.last_updated
            if elapsed > 0:
                bucket.tokens = min(self.burst, bucket.tokens + elapsed * self.fill_rate)
                bucket.last_updated = now

            if bucket.tokens >= tokens:
                bucket.tokens -= tokens
                return True
            return False

    def check(self, key: str | None = None, tokens: int = 1) -> None:
        """Verify tokens can be acquired. Raises RateLimitExceededError if limit is reached."""
        if not self.acquire(key=key, tokens=tokens):
            caller_info = f" for caller '{key}'" if key else ""
            raise RateLimitExceededError(
                f"RATE_LIMIT_EXCEEDED: Exceeded limit of {self.rpm} RPM (burst {int(self.burst)}){caller_info}."
            )

    def reset(self, key: str | None = None) -> None:
        """Reset the rate limiter bucket to full burst capacity."""
        with self._lock:
            if key is not None:
                self._buckets.pop(key, None)
            else:
                self._buckets.clear()
