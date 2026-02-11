from __future__ import annotations

import os
from typing import Optional, Set


def _get_bool(env_name: str, default: bool) -> bool:
    """Return a boolean from an environment variable with a safe default."""
    raw = os.getenv(env_name)
    if raw is None:
        return default

    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    return default


def _get_int(env_name: str, default: int) -> int:
    """Return an integer from an environment variable with a safe default."""
    raw = os.getenv(env_name)
    if raw is None:
        return default

    try:
        return int(raw)
    except ValueError:
        return default


def _get_float(env_name: str, default: float) -> float:
    """Return a float from an environment variable with a safe default."""
    raw = os.getenv(env_name)
    if raw is None:
        return default

    try:
        return float(raw)
    except ValueError:
        return default


def _get_str(env_name: str, default: str) -> str:
    """Return a string from an environment variable with a safe default."""
    raw = os.getenv(env_name)
    if raw is None or raw.strip() == "":
        return default
    return raw


def _get_set(env_name: str, default: Set[str]) -> Set[str]:
    """Return a set of strings from a comma-separated environment variable."""
    raw = os.getenv(env_name)
    if raw is None or raw.strip() == "":
        return set(default)

    values = {item.strip() for item in raw.split(",") if item.strip()}
    return values or set(default)


class Config:
    """Application configuration for the Placement Profile Enricher API."""

    # General App Settings
    DEBUG: bool = _get_bool("PPE_DEBUG", False)
    MAX_CONTENT_LENGTH: int = _get_int(
        "PPE_MAX_CONTENT_LENGTH",
        10 * 1024 * 1024,  # 10 MB
    )
    ALLOWED_EXTENSIONS: Set[str] = _get_set(
        "PPE_ALLOWED_EXTENSIONS",
        {".xlsx"},
    )
    UPLOAD_MIME_TYPES: Set[str] = _get_set(
        "PPE_UPLOAD_MIME_TYPES",
        {
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "application/vnd.ms-excel",
        },
    )

    # Request & Network Settings
    REQUEST_TIMEOUT_SECONDS: int = _get_int(
        "PPE_REQUEST_TIMEOUT_SECONDS",
        10,
    )
    CONNECT_TIMEOUT_SECONDS: int = _get_int(
        "PPE_CONNECT_TIMEOUT_SECONDS",
        5,
    )
    MAX_RETRIES: int = _get_int(
        "PPE_MAX_RETRIES",
        3,
    )
    BACKOFF_BASE_SECONDS: float = _get_float(
        "PPE_BACKOFF_BASE_SECONDS",
        1.0,
    )

    # Rate Limiting (per platform)
    RATE_LIMITS: dict[str, dict[str, float | int]] = {
        "leetcode": {
            "tokens_per_second": _get_float(
                "PPE_RATE_LEETCODE_TOKENS_PER_SECOND",
                0.2,
            ),
            "burst": _get_int(
                "PPE_RATE_LEETCODE_BURST",
                5,
            ),
        },
        "codeforces": {
            "tokens_per_second": _get_float(
                "PPE_RATE_CODEFORCES_TOKENS_PER_SECOND",
                0.5,
            ),
            "burst": _get_int(
                "PPE_RATE_CODEFORCES_BURST",
                5,
            ),
        },
        "github": {
            "tokens_per_second": _get_float(
                "PPE_RATE_GITHUB_TOKENS_PER_SECOND",
                1.0,
            ),
            "burst": _get_int(
                "PPE_RATE_GITHUB_BURST",
                10,
            ),
        },
        "linkedin": {
            "tokens_per_second": _get_float(
                "PPE_RATE_LINKEDIN_TOKENS_PER_SECOND",
                0.1,
            ),
            "burst": _get_int(
                "PPE_RATE_LINKEDIN_BURST",
                3,
            ),
        },
    }

    # Processing Limits
    MAX_ROWS: int = _get_int(
        "PPE_MAX_ROWS",
        150,
    )
    STREAMING_FILE_SIZE_MB: int = _get_int(
        "PPE_STREAMING_FILE_SIZE_MB",
        5,
    )
    STREAMING_CELL_THRESHOLD: int = _get_int(
        "PPE_STREAMING_CELL_THRESHOLD",
        50000,
    )

    # LinkedIn / Selenium Settings
    SELENIUM_ENABLED: bool = _get_bool(
        "PPE_SELENIUM_ENABLED",
        False,
    )
    SELENIUM_HEADLESS: bool = _get_bool(
        "PPE_SELENIUM_HEADLESS",
        True,
    )
    SELENIUM_PAGE_LOAD_TIMEOUT: int = _get_int(
        "PPE_SELENIUM_PAGE_LOAD_TIMEOUT",
        30,
    )

    # Filesystem Paths
    TEMP_DIR: str = _get_str(
        "PPE_TEMP_DIR",
        "temp",
    )
    OUTPUT_DIR: str = _get_str(
        "PPE_OUTPUT_DIR",
        "output",
    )
    PHOTO_DIR: str = _get_str(
        "PPE_PHOTO_DIR",
        "photos",
    )