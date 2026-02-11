from __future__ import annotations

import time


def start_timer() -> float:
    """
    Start a monotonic timer for duration measurement.

    Returns:
        A float timestamp from time.monotonic(), suitable for elapsed_ms().
    """
    return time.monotonic()


def elapsed_ms(start_time: float) -> int:
    """
    Compute elapsed time in milliseconds from a start timestamp.

    Args:
        start_time: A timestamp previously returned by start_timer().

    Returns:
        Elapsed duration in milliseconds, rounded to the nearest integer.

    Raises:
        ValueError: If start_time is invalid or lies in the future.
    """
    if not isinstance(start_time, (int, float)):
        raise ValueError("start_time must be a numeric value from start_timer().")

    now = time.monotonic()
    if start_time > now:
        raise ValueError("start_time cannot be in the future.")

    elapsed = now - start_time
    if elapsed < 0:
        raise ValueError("Elapsed time cannot be negative.")

    return int(round(elapsed * 1000))