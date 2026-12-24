"""Rate limiting strategies (Strategy pattern).

Every strategy exposes the same tiny contract — ``acquire()`` / ``release()`` —
plus an ``async with`` helper, so a fetcher can be given any of them without
knowing which one it got.
"""

from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from collections.abc import Awaitable
from typing import TypeVar

T = TypeVar("T")


class RateLimitStrategy(ABC):
    """Abstract rate limiting strategy."""

    @abstractmethod
    async def acquire(self) -> None:
        """Wait until a request is allowed."""

    @abstractmethod
    def release(self) -> None:
        """Signal that a request finished."""

    async def __aenter__(self) -> RateLimitStrategy:
        await self.acquire()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        self.release()

    async def execute(self, coro: Awaitable[T]) -> T:
        """Run ``coro`` under this strategy."""
        async with self:
            return await coro


class NoRateLimit(RateLimitStrategy):
    """Null object: never waits. Useful for tests and trusted local sources."""

    async def acquire(self) -> None:
        return None

    def release(self) -> None:
        return None


class SemaphoreStrategy(RateLimitStrategy):
    """Caps how many requests run *at the same time*."""

    def __init__(self, max_concurrent: int = 10) -> None:
        if max_concurrent < 1:
            raise ValueError("max_concurrent must be >= 1")
        self.max_concurrent = max_concurrent
        self._semaphore = asyncio.Semaphore(max_concurrent)

    async def acquire(self) -> None:
        await self._semaphore.acquire()

    def release(self) -> None:
        self._semaphore.release()


class TokenBucketStrategy(RateLimitStrategy):
    """Caps how many requests start *per time window*, allowing short bursts.

    The bucket holds up to ``rate`` tokens and refills at ``rate / per`` tokens
    per second; each request consumes one token.
    """

    def __init__(self, rate: int, per: float) -> None:
        if rate < 1 or per <= 0:
            raise ValueError("rate must be >= 1 and per must be > 0")
        self.rate = rate
        self.per = per
        self._tokens = float(rate)
        self._last = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        # The lock serialises waiters so concurrent callers can't overdraw.
        async with self._lock:
            self._refill()
            if self._tokens < 1.0:
                await asyncio.sleep((1.0 - self._tokens) * self.per / self.rate)
                self._refill()
            self._tokens -= 1.0

    def release(self) -> None:
        return None  # tokens refill with time, nothing to give back

    def _refill(self) -> None:
        now = time.monotonic()
        self._tokens = min(self.rate, self._tokens + (now - self._last) * self.rate / self.per)
        self._last = now
