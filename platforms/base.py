from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Literal, Optional

FetchStatus = Literal["success", "error", "skipped"]


@dataclass(frozen=True)
class FetchResult:
    """
    Standardised result object returned by all platform scrapers.

    Attributes:
        status: One of "success", "error", or "skipped".
        data: Structured payload on success, or None otherwise.
        message: Human-readable description of the outcome.
    """

    status: FetchStatus
    data: Optional[Dict[str, Any]]
    message: str

    def __post_init__(self) -> None:
        msg = (self.message or "").strip()
        if not msg:
            raise ValueError("FetchResult.message must be a non-empty string.")

        if self.status == "success" and not isinstance(self.data, dict):
            raise ValueError(
                "FetchResult.data must be a dictionary when status is 'success'."
            )


@dataclass(frozen=True)
class FetchContext:
    """
    Context information passed into each platform scraper.

    Attributes:
        row_id: Positive integer identifying the Excel row.
        rollno: Candidate roll number (may be empty but never None).
        url: Target profile URL to fetch.
    """

    row_id: int
    rollno: str
    url: str

    def __post_init__(self) -> None:
        if self.row_id <= 0:
            raise ValueError("FetchContext.row_id must be a positive integer.")

        cleaned_url = (self.url or "").strip()
        if not cleaned_url:
            raise ValueError("FetchContext.url must be a non-empty string.")

        # Normalise stored values
        object.__setattr__(self, "rollno", (self.rollno or "").strip())
        object.__setattr__(self, "url", cleaned_url)


def success(data: Dict[str, Any], message: str = "ok") -> FetchResult:
    """
    Convenience helper to construct a successful FetchResult.

    Args:
        data: Structured result payload returned by the scraper.
        message: Human-readable success message (defaults to "ok").

    Returns:
        A FetchResult with status "success".
    """
    _ensure_message(message)
    if not isinstance(data, dict):
        raise ValueError("data must be a dictionary for a successful result.")
    return FetchResult(status="success", data=data, message=message.strip())


def error(message: str) -> FetchResult:
    """
    Convenience helper to construct an error FetchResult.

    Args:
        message: Human-readable description of the failure.

    Returns:
        A FetchResult with status "error" and no data.
    """
    _ensure_message(message)
    return FetchResult(status="error", data=None, message=message.strip())


def skipped(message: str) -> FetchResult:
    """
    Convenience helper to construct a skipped FetchResult.

    Args:
        message: Human-readable reason why the fetch was skipped.

    Returns:
        A FetchResult with status "skipped" and no data.
    """
    _ensure_message(message)
    return FetchResult(status="skipped", data=None, message=message.strip())


def _ensure_message(message: str) -> None:
    """Validate that a message string is non-empty and human-readable."""
    if message is None or not str(message).strip():
        raise ValueError("message must be a non-empty, human-readable string.")