from __future__ import annotations

import asyncio

from acnet.infrastructure.background import BackgroundJobs


async def test_one_key_cannot_occupy_every_slot():
    jobs = BackgroundJobs(concurrency=2)
    gate, other = asyncio.Event(), asyncio.Event()

    async def finish_other():
        other.set()

    for _ in range(5):
        assert jobs.submit("slow", gate.wait, key="a")
    assert jobs.submit("quick", finish_other, key="b")
    await asyncio.wait_for(other.wait(), 1)
    gate.set()
    await jobs.drain()


async def test_limits_by_bytes_and_key_are_released_when_jobs_end():
    jobs = BackgroundJobs(max_bytes=10, max_per_key=2)
    gate = asyncio.Event()
    assert jobs.submit("j", gate.wait, key="a", size=8)
    assert not jobs.submit("j", gate.wait, key="b", size=3)
    assert jobs.submit("j", gate.wait, key="a")
    assert not jobs.submit("j", gate.wait, key="a")
    gate.set()
    await jobs.drain()
    await asyncio.sleep(0)
    assert jobs.submit("j", gate.wait, key="a", size=10)
    await jobs.drain()


async def test_one_key_cannot_fill_the_byte_queue():
    jobs = BackgroundJobs(max_bytes=100, max_bytes_per_key=30)
    gate = asyncio.Event()
    assert jobs.submit("j", gate.wait, key="a", size=30)
    assert not jobs.submit("j", gate.wait, key="a", size=1)
    assert jobs.submit("j", gate.wait, key="b", size=30)
    gate.set()
    await jobs.drain()
    await asyncio.sleep(0)
    assert jobs.submit("j", gate.wait, key="a", size=30)
    await jobs.drain()


async def test_failure_and_shutdown_are_contained():
    jobs = BackgroundJobs()

    async def broken():
        raise RuntimeError("x")

    jobs.submit("broken", broken)
    jobs.submit("stuck", asyncio.Event().wait, key="s")
    await jobs.drain(timeout=0.05)
