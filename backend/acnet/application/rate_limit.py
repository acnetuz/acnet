"""In-process sliding-window rate limiter (the backend runs as one process)."""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable, Hashable

from acnet.domain.errors import RateLimited

_PURGE_ABOVE = 10_000


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._limit = limit
        self._window = window_seconds
        self._clock = clock
        self._hits: dict[Hashable, deque[float]] = {}

    def hit(self, key: Hashable) -> None:
        """Counts one attempt; raises RateLimited (without counting it) when the window is full."""
        now = self._clock()
        if len(self._hits) > _PURGE_ABOVE:
            self._hits = {k: v for k, v in self._hits.items() if v[-1] > now - self._window}
        hits = self._hits.setdefault(key, deque())
        while hits and hits[0] <= now - self._window:
            hits.popleft()
        if len(hits) >= self._limit:
            raise RateLimited("too many attempts, try again later")
        hits.append(now)
