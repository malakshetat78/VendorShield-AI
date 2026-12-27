"""Sliding-window rate limiter held in memory.

Fine for one process. When running several workers or instances, implement the same two methods on Redis.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window: int) -> int:
        """Record a hit. Returns 0 if allowed, otherwise the seconds to wait."""
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > 10_000:
                for k in [k for k, q in self._hits.items() if not q or q[-1] < now - window]:
                    del self._hits[k]
            q = self._hits[key]
            while q and q[0] <= now - window:
                q.popleft()
            if len(q) >= limit:
                return max(1, int(q[0] + window - now) + 1)
            q.append(now)
            return 0

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            self._hits.clear() if key is None else self._hits.pop(key, None)


limiter = RateLimiter()
