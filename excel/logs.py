from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional


_ALLOWED_STATUSES = {"success", "error", "skipped"}


def create_log_entry(
    row_id: int,
    platform: str,
    url: Optional[str],
    status: str,
    message: str,
) -> Dict[str, Any]:
    """
    Create a validated, normalised enrichment log entry.

    The returned dictionary has the following keys:
    timestamp, row_id, platform, url, status, message.
    """
    if row_id <= 0:
        raise ValueError("row_id must be a positive integer.")

    normalized_status = status.strip().lower()
    if normalized_status not in _ALLOWED_STATUSES:
        raise ValueError(
            f"status must be one of {_ALLOWED_STATUSES}, got {status!r}."
        )

    if message is None or not str(message).strip():
        raise ValueError("message must be a non-empty, human-readable string.")

    normalized_platform = platform.strip().lower()

    cleaned_url: Optional[str]
    if url is None:
        cleaned_url = None
    else:
        text = str(url).strip()
        cleaned_url = text or None

    timestamp = datetime.now(timezone.utc).isoformat()

    return {
        "timestamp": timestamp,
        "row_id": row_id,
        "platform": normalized_platform,
        "url": cleaned_url,
        "status": normalized_status,
        "message": str(message).strip(),
    }