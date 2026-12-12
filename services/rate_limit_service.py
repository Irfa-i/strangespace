"""In-memory thread-safe sliding-window rate limiter using hashed identifiers."""

from __future__ import annotations

import hashlib
import hmac
import math
import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    """Thread-safe sliding-window rate limiter keyed by hashed actor identifiers."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def check(self, action: str, actor_hash: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        """Record an attempt if within limit; otherwise return (False, retry_after)."""
        now = time.monotonic()
        cutoff = now - window_seconds
        key = (action, actor_hash)

        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= limit:
                retry_after = max(1, math.ceil(bucket[0] + window_seconds - now))
                return False, retry_after

            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        """Clear all recorded rate-limit buckets (for testing)."""
        with self._lock:
            self._buckets.clear()


rate_limiter = RateLimiter()


def hash_rate_limit_actor(raw_identifier: str, salt: str) -> str:
    """Derive a non-reversible HMAC hash for rate limiting without storing raw IPs."""
    return hmac.new(
        salt.encode("utf-8"),
        f"rl:{raw_identifier}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
