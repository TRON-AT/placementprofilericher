from __future__ import annotations

import time
from typing import Callable, TypeVar


T = TypeVar("T")


def retry_with_backoff(
    func: Callable[[], T],
    max_retries: int,
    backoff_base_seconds: float,
) -> T:
    """
    Execute a callable with exponential backoff retries.

    The function is invoked immediately. On exception, it is retried up to
    `max_retries` times, sleeping between attempts using exponential backoff:
    backoff_base_seconds * (2 ** attempt). The last exception is re-raised.
    """
    if max_retries < 0:
        raise ValueError("max_retries must be greater than or equal to zero.")
    if backoff_base_seconds <= 0:
        raise ValueError("backoff_base_seconds must be greater than zero.")

    attempt = 0
    while True:
        try:
            return func()
        except Exception:
            if attempt >= max_retries:
                raise

            sleep_seconds = backoff_base_seconds * (2 ** attempt)
            time.sleep(sleep_seconds)
            attempt += 1