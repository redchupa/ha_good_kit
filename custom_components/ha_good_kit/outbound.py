"""Outbound request pacing, rate-limit budgets, and shared TTL cache."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from email.utils import parsedate_to_datetime
import math
import time
from typing import Any, TypeVar

T = TypeVar("T")

GAP_SECONDS = 10.0
FIRST_WAIT_SECONDS = 2.0


class OutboundBusy(Exception):
    """Raised when per-host pacing or upstream cooldown defers a request."""

    def __init__(self, wait_seconds: float) -> None:
        self.seconds = max(1, int(math.ceil(wait_seconds)))
        super().__init__(
            f"외부 서버 보호를 위해 {self.seconds}초 후 다시 조회해 주세요. / "
            f"Please try again in {self.seconds} seconds."
        )


def _parse_retry_after(header: str | None, now: float) -> float:
    if not header:
        return 0.0
    val = header.strip()
    if val.isascii() and val.isdecimal():
        return float(val)
    try:
        dt = parsedate_to_datetime(val)
        return max(0.0, dt.timestamp() - now)
    except (TypeError, ValueError, OSError):
        return 0.0


RunBlocking = Callable[..., Awaitable[Any]]


async def run_blocking(func: Callable[..., T], *args: Any) -> T:
    """Run blocking work on the loop's default executor.

    Home Assistant installs its own executor as the loop default, so this is
    the same pool hass.async_add_executor_job uses. Modules without a hass
    reference (store, LAN helpers) use this; views pass hass.async_add_executor_job.
    """
    return await asyncio.get_running_loop().run_in_executor(None, func, *args)


class OutboundPolicy:
    """Enforces per-host minimum spacing, global concurrency caps, and 429/503 cooldown."""

    def __init__(
        self,
        *,
        gap: float = GAP_SECONDS,
        first_wait: float = FIRST_WAIT_SECONDS,
        max_active: int = 3,
        max_hosts: int = 256,
    ) -> None:
        self._gap = gap
        self._first_wait = first_wait
        self._max_active = max_active
        self._max_hosts = max_hosts
        self._hosts: dict[str, dict[str, Any]] = {}
        self._active = 0
        self._next_start = 0.0

    async def run(self, host: str, work: Callable[[Callable[[int, str | None], None]], Awaitable[T]]) -> T:
        key = host.lower().rstrip(".")
        now = time.monotonic()
        stale = [k for k, v in self._hosts.items() if not v["active"] and v["until"] <= now]
        for k in stale:
            del self._hosts[k]

        entry = self._hosts.get(key) or {"active": False, "until": 0.0, "paused": False}
        if entry["active"] or entry["paused"]:
            if entry["until"] > now or entry["active"]:
                raise OutboundBusy(max(self._gap, entry["until"] - now))
            entry["paused"] = False

        if self._active >= self._max_active or (
            key not in self._hosts and len(self._hosts) >= self._max_hosts
        ):
            raise OutboundBusy(self._gap)

        start = max(now + self._first_wait, entry["until"], self._next_start)
        self._next_start = start + self._first_wait
        self._hosts[key] = entry
        entry["active"] = True
        self._active += 1

        def observe(status: int, retry_after: str | None = None) -> None:
            if status not in (429, 503):
                return
            cooldown = max(60.0, _parse_retry_after(retry_after, time.time()))
            entry["paused"] = True
            entry["until"] = time.monotonic() + cooldown
            raise OutboundBusy(cooldown)

        try:
            delay = start - now
            if delay > 0:
                await asyncio.sleep(delay)
            return await work(observe)
        finally:
            entry["active"] = False
            entry["until"] = max(entry["until"], time.monotonic() + self._gap)
            self._active -= 1


class RouteBudget:
    """Sliding-window per-minute and concurrency guard for API endpoints."""

    def __init__(self, max_active: int = 6, per_minute: int = 30) -> None:
        self.max_active = max_active
        self.per_minute = per_minute
        self._active = 0
        self._starts: list[float] = []

    def acquire(self) -> None:
        now = time.monotonic()
        self._starts = [t for t in self._starts if now - t < 60.0]
        if self._active >= self.max_active or len(self._starts) >= self.per_minute:
            wait = (
                max(1.0, self._starts[0] + 60.0 - now)
                if len(self._starts) >= self.per_minute
                else 10.0
            )
            raise OutboundBusy(wait)
        self._active += 1
        self._starts.append(now)

    def release(self) -> None:
        self._active = max(0, self._active - 1)


class CachedLookup:
    """Shares in-flight work and caches fixed public datasets for ttl_seconds."""

    def __init__(self, ttl_seconds: float) -> None:
        self._ttl = ttl_seconds
        self._value: Any = None
        self._expires = 0.0
        self._lock = asyncio.Lock()

    def _fresh(self) -> bool:
        return time.monotonic() < self._expires and self._value is not None

    async def get(self, loader: Callable[[], Awaitable[T]]) -> T:
        if self._fresh():
            return self._value
        # Callers that arrive while a load runs wait on the lock and then reuse
        # its result, so only one request goes out (no detached task needed).
        async with self._lock:
            if self._fresh():
                return self._value
            result = await loader()
            self._value = result
            self._expires = time.monotonic() + self._ttl
            return result
