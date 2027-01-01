"""Sliding-window limits held in memory, so each process counts separately."""

import math
import threading
import time
from collections import deque

from app.services.errors import TooManyRequests


class RateLimiter:
    MAX_KEYS = 10_000

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_s: float) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._hits) >= self.MAX_KEYS and key not in self._hits:
                self._hits.clear()  # bounds memory if someone sprays keys
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] >= window_s:
                hits.popleft()
            if len(hits) >= limit:
                wait = math.ceil(window_s - (now - hits[0]))
                raise TooManyRequests("Too many requests. Try again later.", retry_after=wait)
            hits.append(now)
