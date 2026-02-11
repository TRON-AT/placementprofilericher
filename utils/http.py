from __future__ import annotations

from typing import Optional, Tuple

import requests

from config import Config


def get_http_session() -> requests.Session:
    """
    Create and configure a reusable HTTP session.

    The session is configured with sensible default headers and does not
    mount any retry adapters; retry and backoff behaviour is handled
    elsewhere in the application.
    """
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": "PlacementProfileEnricher/1.0 (+https://example.com)",
            "Accept": "text/html,application/xhtml+xml",
        }
    )
    return session


def safe_get(
    session: requests.Session,
    url: str,
    timeout: Optional[Tuple[float, float]] = None,
) -> requests.Response:
    """
    Perform a safe HTTP GET request using the provided session.

    The URL must start with http:// or https://. Timeouts default to values
    from Config when not explicitly provided. This function does not parse
    response content or perform retries.

    Raises:
        ValueError: If the URL scheme is not HTTP or HTTPS.
        TimeoutError: If the request times out.
        ConnectionError: For network-related failures.
    """
    url_stripped = url.strip()
    url_lower = url_stripped.lower()
    if not (url_lower.startswith("http://") or url_lower.startswith("https://")):
        raise ValueError("URL must start with http:// or https://.")

    if timeout is None:
        timeout = (
            float(Config.CONNECT_TIMEOUT_SECONDS),
            float(Config.REQUEST_TIMEOUT_SECONDS),
        )

    try:
        return session.get(url_stripped, timeout=timeout)
    except requests.exceptions.Timeout as exc:
        raise TimeoutError(f"Request timed out while fetching {url_stripped!r}.") from exc
    except requests.exceptions.RequestException as exc:
        raise ConnectionError(
            f"Network error while fetching {url_stripped!r}: {exc}"
        ) from exc