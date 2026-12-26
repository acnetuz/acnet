"""Bounded background jobs: work that must neither delay nor fail the request that triggered it."""

from __future__ import annotations

import asyncio
import logging
from collections import Counter
from collections.abc import Awaitable, Callable

log = logging.getLogger(__name__)


class BackgroundJobs:
    """Implements application.ports.Background.

    Waiting jobs may hold whole letters, so the queue is bounded by bytes (in total and per key) as well
    as by count, and one key (a user, an institution) runs a single job at a time, so it cannot occupy
    every slot.
    """

    def __init__(
        self,
        *,
        concurrency: int = 4,
        max_pending: int = 1000,
        max_bytes: int = 100_000_000,
        max_per_key: int = 100,
        max_bytes_per_key: int = 40_000_000,  # one largest inbound letter with its decoded files fits
    ) -> None:
        self._slots = asyncio.Semaphore(concurrency)
        self._max_pending = max_pending
        self._max_bytes = max_bytes
        self._max_per_key = max_per_key
        self._max_bytes_per_key = max_bytes_per_key
        self._bytes = 0
        self._per_key: Counter[str] = Counter()
        self._key_bytes: Counter[str] = Counter()
        self._locks: dict[str, asyncio.Lock] = {}
        self._tasks: set[asyncio.Task[None]] = set()

    def submit(self, label: str, job: Callable[[], Awaitable[object]], *, key: str = "", size: int = 0) -> bool:
        """Returns False, and logs, when a limit is reached; the caller decides whom to tell."""
        if (
            len(self._tasks) >= self._max_pending
            or self._bytes + size > self._max_bytes
            or self._per_key[key] >= self._max_per_key
            or self._key_bytes[key] + size > self._max_bytes_per_key
        ):
            log.warning("%s dropped: queue is full (%d jobs, %d bytes)", label, len(self._tasks), self._bytes)
            return False
        self._bytes += size
        self._per_key[key] += 1
        self._key_bytes[key] += size
        task = asyncio.create_task(self._run(label, job, self._locks.setdefault(key, asyncio.Lock())))
        self._tasks.add(task)
        task.add_done_callback(lambda done: self._finished(done, key, size))
        return True

    def _finished(self, task: asyncio.Task[None], key: str, size: int) -> None:
        self._tasks.discard(task)
        self._bytes -= size
        self._per_key[key] -= 1
        self._key_bytes[key] -= size
        if not self._per_key[key]:
            del self._per_key[key]
            del self._key_bytes[key]
            del self._locks[key]

    async def _run(self, label: str, job: Callable[[], Awaitable[object]], turn: asyncio.Lock) -> None:
        async with turn, self._slots:
            try:
                await job()
            except Exception as exc:
                log.warning("%s failed: %s", label, type(exc).__name__)

    async def drain(self, timeout: float = 20.0) -> None:
        """Waits for pending jobs on shutdown, then cancels the rest."""
        if not self._tasks:
            return
        _, late = await asyncio.wait(self._tasks, timeout=timeout)
        for task in late:
            task.cancel()
        if late:
            log.warning("%d background jobs cancelled at shutdown", len(late))
            await asyncio.wait(late)
