from __future__ import annotations

import threading
import time
from typing import Callable, Dict, Mapping, TypeVar

from config import Config


T = TypeVar("T")


class TokenBucket:
    """
    Simple token-bucket rate limiter.

    Tokens accumulate over time up to the configured burst capacity.
    The acquire() method blocks (with sleep) until a token is available.
    """

    def __init__(self, tokens_per_second: float, burst: int) -> None:
        if tokens_per_second <= 0:
            raise ValueError("tokens_per_second must be positive")
        if burst <= 0:
            raise ValueError("burst must be positive")

        self._rate = float(tokens_per_second)
        self._capacity = float(burst)
        self._tokens = float(burst)
        self._last_refill = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        """
        Block until a single token is available.

        This method never busy-waits; it sleeps for the minimum amount of time
        required for the next token to become available.
        """
        while True:
            now = time.monotonic()
            with self._lock:
                elapsed = now - self._last_refill
                if elapsed > 0:
                    self._tokens = min(
                        self._capacity,
                        self._tokens + elapsed * self._rate,
                    )
                    self._last_refill = now

                if self._tokens >= 1.0:
                    self._tokens -= 1.0
                    return

                # Compute how long until the next token is available.
                needed = 1.0 - self._tokens
                wait_seconds = needed / self._rate if self._rate > 0 else 0.0

            if wait_seconds <= 0:
                # In the unlikely event of rounding issues, loop immediately.
                continue

            time.sleep(wait_seconds)


class PlatformScheduler:
    """
    Per-platform scheduler that gates execution behind a token bucket.

    The run() method acquires a token and then executes the provided task.
    """

    def __init__(self, name: str, bucket: TokenBucket) -> None:
        self._name = name
        self._bucket = bucket

    def run(self, task: Callable[[], T]) -> T:
        """Acquire a token and then execute the given task callable."""
        self._bucket.acquire()
        return task()


class TokenBucketScheduler:
    """
    Coordinator for per-platform token-bucket schedulers.

    A separate TokenBucket is created for each platform using configuration
    from Config.RATE_LIMITS. The call() method enforces per-platform rate
    limits while allowing the controller to iterate rows in a simple loop.
    """

    def __init__(self, rate_limits: Mapping[str, Mapping[str, float | int]] | None = None) -> None:
        limits = rate_limits or Config.RATE_LIMITS
        self._schedulers: Dict[str, PlatformScheduler] = {}

        for platform, cfg in limits.items():
            tokens_per_second = float(cfg.get("tokens_per_second", 1.0))
            burst = int(cfg.get("burst", 1))
            bucket = TokenBucket(tokens_per_second=tokens_per_second, burst=burst)
            self._schedulers[platform] = PlatformScheduler(platform, bucket)

    def call(self, platform: str, func: Callable[..., T], *args, **kwargs) -> T:
        """
        Execute the given callable for the specified platform under rate limiting.

        The scheduler never raises due to timing concerns; it will block using
        sleep() until the platform's token bucket permits execution.
        """
        scheduler = self._schedulers.get(platform)
        if scheduler is None:
            # If no scheduler is configured for this platform, execute immediately.
            return func(*args, **kwargs)

        return scheduler.run(lambda: func(*args, **kwargs))