from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from time import perf_counter
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional

from config import Config
from excel.reader import get_excel_reader
from excel.writer import write_enriched_excel
from images.photo_store import save_profile_photo
from platforms.codeforces import fetch as fetch_codeforces
from platforms.github import fetch as fetch_github
from platforms.leetcode import fetch as fetch_leetcode
from platforms.linkedin import fetch as fetch_linkedin
from enrich.scheduler import TokenBucketScheduler
from utils.summary import build_summary
from utils.zipstream import create_zip_response
from enrich.validator import normalize_headers, validate_excel_file, validate_headers


@dataclass
class RowContext:
    """Context for a single Excel row being processed."""

    job_id: str
    row_index: int
    values: Mapping[str, Any]


@dataclass
class PlatformResult:
    """Structured result for a single platform fetch call."""

    platform: str
    success: bool
    data: Optional[Mapping[str, Any]]
    error: Optional[str] = None
    url: Optional[str] = None


@dataclass
class LogEntry:
    """In-memory representation of an enrichment log entry."""

    timestamp: datetime
    job_id: str
    row_index: int
    platform: str
    url: Optional[str]
    status: str
    message: str


class FatalEnrichmentError(Exception):
    """Raised when a non-recoverable error occurs during enrichment."""


from platforms.base import FetchContext, FetchResult
PlatformFetcher = Callable[[FetchContext], FetchResult]

PLATFORM_FETCHERS: Dict[str, PlatformFetcher] = {
    "leetcode": fetch_leetcode,
    "codeforces": fetch_codeforces,
    "github": fetch_github,
    "linkedin": fetch_linkedin,
}


def run_enrichment(uploaded_file: Any) -> "Response":
    """
    Orchestrate the full enrichment flow for an uploaded Excel file.

    The returned object is a Flask Response containing a streaming ZIP file
    with `enriched.xlsx` and `summary.json`.
    """
    job_id = _generate_job_id()
    start_time = perf_counter()

    reader, header_mapping, temp_file_path = _prepare_reader(uploaded_file)
    scheduler = _init_scheduler()

    logs: List[LogEntry] = []
    enriched_rows = _process_rows(
        job_id=job_id,
        reader=reader,
        header_mapping=header_mapping,
        scheduler=scheduler,
        logs=logs,
    )

    if not enriched_rows:
        raise FatalEnrichmentError("Uploaded Excel file contains no data rows.")

    duration_ms = _calculate_duration_ms(start_time)
    summary = build_summary(
        job_id=job_id,
        total_rows=len(enriched_rows),
        duration_ms=duration_ms,
        logs=logs,
    )

    import os
    output_file = os.path.abspath(f"temp/{job_id}_enriched.xlsx")
    write_enriched_excel(
        input_file_path=temp_file_path,
        output_file_path=output_file,
        rows_data=[row.values for row in enriched_rows],
        column_mapping=header_mapping,
        logs=[{
            "timestamp": log.timestamp.isoformat(),
            "row_id": log.row_index,
            "platform": log.platform,
            "url": log.url,
            "status": log.status,
            "message": log.message,
        } for log in logs],
    )

    # Clean up temp file
    os.unlink(temp_file_path)

    # Create summary JSON file
    import json
    summary_file = os.path.abspath(f"temp/{job_id}_summary.json")
    with open(summary_file, 'w') as f:
        json.dump(summary, f, indent=2)

    return create_zip_response(
        files={
            "enriched.xlsx": output_file,
            "summary.json": summary_file,
        },
        zip_name=f"{job_id}_enriched.zip"
    )


def _prepare_reader(uploaded_file: Any) -> tuple[Any, Mapping[str, str], str]:
    """Validate the uploaded Excel file and create an appropriate reader."""
    validate_excel_file(uploaded_file)

    # Save uploaded file to temporary location
    import tempfile
    import os
    
    with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as temp_file:
        uploaded_file.save(temp_file.name)
        temp_file_path = temp_file.name

    reader = get_excel_reader(
        file_path=temp_file_path,
        column_mapping={},
    )

    headers = getattr(reader, "headers", None)
    if headers is None:
        # Clean up temp file before raising error
        os.unlink(temp_file_path)
        raise FatalEnrichmentError("Excel reader did not expose header information.")

    header_mapping = normalize_headers(headers)
    validate_headers(header_mapping)

    # Store temp file path for later use
    return reader, header_mapping, temp_file_path


def _init_scheduler() -> TokenBucketScheduler:
    """Initialise the per-platform rate limit scheduler."""
    return TokenBucketScheduler(rate_limits=Config.RATE_LIMITS)


def _process_rows(
    job_id: str,
    reader: Any,
    header_mapping: Mapping[str, str],
    scheduler: TokenBucketScheduler,
    logs: List[LogEntry],
) -> List[RowContext]:
    """Process all rows in the Excel file using round-robin scheduling."""
    enriched_rows: List[RowContext] = []

    rows_iter: Iterable[Mapping[str, Any]] = reader.iter_rows()
    for row_index, row_values in enumerate(rows_iter, start=1):
        row_ctx = RowContext(job_id=job_id, row_index=row_index, values=row_values)
        platform_results = _process_single_row(
            row_ctx=row_ctx,
            header_mapping=header_mapping,
            scheduler=scheduler,
            logs=logs,
        )
        _attach_linkedin_photos(row_ctx, platform_results)
        enriched_rows.append(row_ctx)

    return enriched_rows


def _process_single_row(
    row_ctx: RowContext,
    header_mapping: Mapping[str, str],
    scheduler: TokenBucketScheduler,
    logs: List[LogEntry],
) -> Dict[str, PlatformResult]:
    """Process one row across all platforms."""
    results: Dict[str, PlatformResult] = {}

    for platform, fetcher in PLATFORM_FETCHERS.items():
        result = _call_platform(
            platform=platform,
            fetcher=fetcher,
            row_ctx=row_ctx,
            header_mapping=header_mapping,
            scheduler=scheduler,
            logs=logs,
        )
        results[platform] = result

    return results


def _call_platform(
    platform: str,
    fetcher: PlatformFetcher,
    row_ctx: RowContext,
    header_mapping: Mapping[str, str],
    scheduler: TokenBucketScheduler,
    logs: List[LogEntry],
) -> PlatformResult:
    """Invoke a single platform fetch via the scheduler, capturing errors as needed."""
    url = _extract_platform_url(row_ctx.values, platform, header_mapping)

    try:
        # Create FetchContext for the platform fetcher
        from platforms.base import FetchContext
        fetch_context = FetchContext(
            row_id=row_ctx.row_index,
            rollno=row_ctx.values.get("RollNo", ""),
            url=url or ""
        )
        
        data = scheduler.call(platform, fetcher, fetch_context)
        result = PlatformResult(
            platform=platform,
            success=True,
            data=data,
            error=None,
            url=url,
        )
        _append_log(
            logs=logs,
            job_id=row_ctx.job_id,
            row_index=row_ctx.row_index,
            platform=platform,
            url=url,
            status="success",
            message="Fetch succeeded",
        )
        return result
    except Exception as exc:  # Platform-level errors must not abort the job.
        message = str(exc) or "Platform fetch failed"
        _append_log(
            logs=logs,
            job_id=row_ctx.job_id,
            row_index=row_ctx.row_index,
            platform=platform,
            url=url,
            status="error",
            message=message,
        )
        return PlatformResult(
            platform=platform,
            success=False,
            data=None,
            error=message,
            url=url,
        )


def _attach_linkedin_photos(
    row_ctx: RowContext,
    platform_results: Dict[str, PlatformResult],
) -> None:
    """Persist LinkedIn photos using the photo store, when available."""
    linkedin_result = platform_results.get("linkedin")
    if not linkedin_result or not linkedin_result.success or not linkedin_result.data:
        return

    photo_bytes = linkedin_result.data.get("photo_bytes")
    if photo_bytes:
        save_profile_photo(
            image_bytes=photo_bytes,
            identifier=f"{row_ctx.job_id}_{row_ctx.row_index}",
        )


def _append_log(
    logs: List[LogEntry],
    job_id: str,
    row_index: int,
    platform: str,
    url: Optional[str],
    status: str,
    message: str,
) -> None:
    """Append a single log entry to the in-memory accumulator."""
    logs.append(
        LogEntry(
            timestamp=_now_utc(),
            job_id=job_id,
            row_index=row_index,
            platform=platform,
            url=url,
            status=status,
            message=message,
        )
    )


def _extract_platform_url(
    row_values: Mapping[str, Any],
    platform: str,
    header_mapping: Mapping[str, str],
) -> Optional[str]:
    """Best-effort extraction of the profile URL for a platform."""
    normalized_key = f"{platform}_url"
    source_key = header_mapping.get(normalized_key, normalized_key)
    raw = row_values.get(source_key)
    if raw is None:
        return None
    text = str(raw).strip()
    return text or None


def _generate_job_id() -> str:
    """Generate a unique job identifier."""
    # Delayed import to avoid any side effects at module import time.
    from uuid import uuid4

    return uuid4().hex


def _now_utc() -> datetime:
    """Return the current UTC time."""
    return datetime.now(timezone.utc)


def _calculate_duration_ms(start_time: float) -> int:
    """Compute total duration in milliseconds."""
    elapsed = perf_counter() - start_time
    return int(round(elapsed * 1000))