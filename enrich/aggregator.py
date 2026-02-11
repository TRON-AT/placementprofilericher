from __future__ import annotations

import time
from collections import defaultdict
from typing import Dict, List, MutableMapping

from platforms.base import FetchResult, FetchStatus


class ResultAggregator:
    """
    Aggregate per-row, per-platform FetchResults into metrics and summary data.

    This class is responsible for:
      - Tracking per-platform success, error, and skipped counts.
      - Capturing a small sample of error messages per platform.
      - Providing helpers to extract Excel-ready enriched fields.
      - Building a deterministic, machine-readable summary dictionary.
    """

    def __init__(self, total_rows: int) -> None:
        """
        Initialize a new ResultAggregator.

        Args:
            total_rows: Total number of rows processed by the enrichment job.
        """
        self._total_rows: int = max(int(total_rows), 0)
        self._platform_stats: MutableMapping[str, Dict[str, object]] = defaultdict(
            lambda: {
                "success_count": 0,
                "error_count": 0,
                "skipped_count": 0,
                "sample_errors": [],  # type: ignore[list-item]
            }
        )
        self._start_time: float = time.monotonic()

    def record(self, platform: str, row_id: int, result: FetchResult) -> None:
        """
        Record the outcome of a single platform fetch.

        This method must never raise, even if the result object is malformed.
        """
        try:
            key = (platform or "").lower()
            if not key:
                return

            stats = self._platform_stats[key]

            status: FetchStatus | str = getattr(result, "status", "skipped") or "skipped"

            if status == "success":
                stats["success_count"] = int(stats["success_count"]) + 1  # type: ignore[assignment]
            elif status == "error":
                stats["error_count"] = int(stats["error_count"]) + 1  # type: ignore[assignment]
                message = str(getattr(result, "message", "")).strip()
                if message:
                    sample_errors: List[str] = stats["sample_errors"]  # type: ignore[assignment]
                    if message not in sample_errors and len(sample_errors) < 3:
                        sample_errors.append(message)
            else:
                stats["skipped_count"] = int(stats["skipped_count"]) + 1  # type: ignore[assignment]
        except Exception:
            # Aggregation must never interfere with the main processing flow.
            return

    def extract_enriched_fields(
        self,
        platform: str,
        result: FetchResult,
    ) -> Dict[str, object]:
        """
        Extract Excel-ready enriched fields from a successful FetchResult.

        Args:
            platform: Platform name (unused, but reserved for future routing).
            result: FetchResult instance for a given row and platform.

        Returns:
            A shallow copy of result.data if status is "success" and data is a dict,
            otherwise an empty dict.
        """
        try:
            if getattr(result, "status", None) != "success":
                return {}

            data = getattr(result, "data", None)
            if not isinstance(data, dict):
                return {}

            # Shallow copy to protect internal structures.
            return dict(data)
        except Exception:
            return {}

    def build_summary(self) -> Dict[str, object]:
        """
        Build a machine-readable summary of the enrichment job.

        The summary includes:
          - total_rows
          - total_duration_ms
          - platform-wise success/error/skip counts and success_rate
          - a small sample of error messages per platform
        """
        now = time.monotonic()
        elapsed_seconds = max(now - self._start_time, 0.0)
        total_duration_ms = int(round(elapsed_seconds * 1000))

        platforms_summary: Dict[str, Dict[str, object]] = {}
        for platform in sorted(self._platform_stats.keys()):
            stats = self._platform_stats[platform]

            success_count = int(stats.get("success_count", 0) or 0)
            error_count = int(stats.get("error_count", 0) or 0)
            skipped_count = int(stats.get("skipped_count", 0) or 0)
            sample_errors = list(stats.get("sample_errors", []))  # type: ignore[list-item]

            if self._total_rows > 0:
                success_rate = round(success_count / self._total_rows, 2)
            else:
                success_rate = 0.0

            platforms_summary[platform] = {
                "success_rate": success_rate,
                "success_count": success_count,
                "error_count": error_count,
                "skipped_count": skipped_count,
                "sample_errors": sample_errors,
            }

        return {
            "total_rows": self._total_rows,
            "total_duration_ms": total_duration_ms,
            "platforms": platforms_summary,
        }