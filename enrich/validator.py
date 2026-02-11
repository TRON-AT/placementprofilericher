from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional

from config import Config


class InvalidFileError(Exception):
    """Raised when the uploaded Excel file is invalid."""


class InvalidHeaderError(Exception):
    """Raised when the Excel headers are missing or malformed."""


@dataclass(frozen=True)
class ValidatedFile:
    """Validated representation of an uploaded Excel file."""

    filename: str
    mimetype: str
    size: Optional[int]
    file_obj: Any


@dataclass(frozen=True)
class ColumnMapping:
    """Mapping from logical column names to actual header names."""

    logical_to_actual: Dict[str, str]
    raw_headers: List[str]


_ALLOWED_EXTENSIONS = {".xlsx"}

_LOGICAL_HEADERS_BY_NORMALIZED_NAME: Dict[str, str] = {
    "rollno": "RollNo",
    "leetcodeurl": "LeetCodeURL",
    "codeforcesurl": "CodeforcesURL",
    "linkedinurl": "LinkedInURL",
    "githuburl": "GitHubURL",
}

_URL_PATTERN = re.compile(r"^https?://", re.IGNORECASE)


def validate_upload(file_obj: Any) -> ValidatedFile:
    """
    Validate the uploaded Excel file object and return a structured wrapper.

    This performs presence, extension, MIME type, and size checks.
    """
    if file_obj is None:
        raise InvalidFileError("No file was provided for upload.")

    filename = _extract_filename(file_obj)
    if not filename:
        raise InvalidFileError("Uploaded file must have a filename.")

    _validate_extension(filename)

    mimetype = _extract_mimetype(file_obj)
    _validate_mimetype(mimetype)

    size = _extract_size(file_obj)
    _validate_size(size)

    return ValidatedFile(
        filename=filename,
        mimetype=mimetype,
        size=size,
        file_obj=file_obj,
    )


def validate_and_map_columns(headers: List[str]) -> ColumnMapping:
    """
    Validate and normalize the Excel header row.

    Returns a mapping from logical column names to the actual header names
    present in the file. At least one platform URL column must be present.
    """
    if not headers:
        raise InvalidHeaderError("The Excel file does not contain any header row.")

    logical_to_actual: Dict[str, str] = {}

    for header in headers:
        if not isinstance(header, str):
            continue
        normalized = _normalize_header_name(header)
        logical_name = _LOGICAL_HEADERS_BY_NORMALIZED_NAME.get(normalized)
        if logical_name and logical_name not in logical_to_actual:
            logical_to_actual[logical_name] = header

    if not _has_any_platform_column(logical_to_actual):
        raise InvalidHeaderError(
            "At least one platform URL column (LeetCode, Codeforces, LinkedIn, GitHub) "
            "must be present in the Excel header row."
        )

    return ColumnMapping(logical_to_actual=logical_to_actual, raw_headers=list(headers))


def sanitize_url(raw: Optional[str]) -> Optional[str]:
    """
    Trim and validate a potential URL value.

    Returns a cleaned URL string or None if the value is empty or clearly invalid.
    """
    if raw is None:
        return None

    text = str(raw).strip()
    if not text:
        return None

    if not _URL_PATTERN.match(text):
        return None

    return text


def normalize_headers(headers: List[str]) -> Mapping[str, str]:
    """
    Backwards-compatible header normalisation wrapper.
    Returns the logical-to-actual mapping used by the controller.
    """
    mapping = validate_and_map_columns(headers)
    return mapping.logical_to_actual


def validate_headers(header_mapping: Mapping[str, str] | ColumnMapping) -> None:
    """
    Backwards-compatible header validation wrapper.

    Ensures that at least one platform URL column exists.
    """
    if not header_mapping:
        raise InvalidHeaderError("No recognised header columns were found.")

    # Handle both dict and ColumnMapping objects
    if isinstance(header_mapping, dict):
        mapping_dict = header_mapping
    elif hasattr(header_mapping, 'logical_to_actual'):
        mapping_dict = header_mapping.logical_to_actual
    else:
        raise InvalidHeaderError("Invalid header mapping type provided.")

    if not _has_any_platform_column(mapping_dict):
        raise InvalidHeaderError(
            "At least one platform URL column (LeetCode, Codeforces, LinkedIn, GitHub) "
            "must be present in the Excel header row."
        )


def validate_excel_file(file_obj: Any) -> None:
    """
    Backwards-compatible Excel file validation wrapper.

    Reuses the validate_upload() logic; the return value is ignored by callers.
    """
    validate_upload(file_obj)


def _extract_filename(file_obj: Any) -> str:
    """Best-effort extraction of a filename from the uploaded object."""
    filename = getattr(file_obj, "filename", None)
    if isinstance(filename, str):
        return filename.strip()
    return ""


def _validate_extension(filename: str) -> None:
    """Validate that the filename has an allowed extension."""
    _, ext = os.path.splitext(filename)
    ext = ext.lower()
    if ext not in _ALLOWED_EXTENSIONS:
        raise InvalidFileError("File must have a .xlsx extension.")


def _extract_mimetype(file_obj: Any) -> str:
    """Best-effort extraction of MIME type from the uploaded object."""
    mimetype = getattr(file_obj, "mimetype", None) or getattr(
        file_obj, "content_type", ""
    )
    return str(mimetype).strip()


def _validate_mimetype(mimetype: str) -> None:
    """Validate MIME type against the configured allowed upload types."""
    if not mimetype:
        raise InvalidFileError("Uploaded file does not have a MIME type.")

    if mimetype not in Config.UPLOAD_MIME_TYPES:
        raise InvalidFileError(
            "Uploaded file must be an Excel .xlsx document "
            "(unexpected MIME type received)."
        )


def _extract_size(file_obj: Any) -> Optional[int]:
    """
    Best-effort extraction of the file size.

    Uses standard attributes such as `content_length` when available.
    """
    size = getattr(file_obj, "content_length", None)
    if isinstance(size, int) and size >= 0:
        return size
    return None


def _validate_size(size: Optional[int]) -> None:
    """Validate that the file size does not exceed configured limits."""
    if size is None:
        return

    if size > Config.MAX_CONTENT_LENGTH:
        raise InvalidFileError(
            "Uploaded file is too large. Please upload a smaller Excel file."
        )


def _normalize_header_name(header: str) -> str:
    """Normalise a header name for matching (case and spacing insensitive)."""
    simplified = re.sub(r"[\s_]+", "", header)
    return simplified.strip().lower()


def _has_any_platform_column(logical_to_actual: Dict[str, str]) -> bool:
    """Return True if at least one platform URL column is present."""
    platform_keys = {"LeetCodeURL", "CodeforcesURL", "LinkedInURL", "GitHubURL"}
    return any(key in logical_to_actual for key in platform_keys)