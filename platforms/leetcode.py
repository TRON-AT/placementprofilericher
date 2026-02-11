from __future__ import annotations

import json
import re
from typing import Any, Dict, Optional

from bs4 import BeautifulSoup

from config import Config
from platforms.base import FetchContext, FetchResult, error, skipped, success
from utils.http import get_http_session, safe_get
from utils.retry import retry_with_backoff


def fetch(context: FetchContext) -> FetchResult:
    """
    Fetch LeetCode global contest rank for a candidate.

    This scraper:
      - Validates and normalises a public LeetCode profile URL.
      - Fetches the profile HTML using a shared HTTP session and retry helper.
      - Attempts to extract the user's global contest rank from the page or
        embedded JSON.
      - Returns a FetchResult containing `LC_Global_Contest_Rank` on success.
    """
    try:
        profile_url = _normalize_leetcode_url(context.url)
    except ValueError:
        return skipped("invalid LeetCode URL")

    session = get_http_session()

    def _do_request():
        return safe_get(session, profile_url)

    try:
        response = retry_with_backoff(
            _do_request,
            max_retries=Config.MAX_RETRIES,
            backoff_base_seconds=Config.BACKOFF_BASE_SECONDS,
        )
    except (TimeoutError, ConnectionError) as exc:
        return error(f"Network error while fetching LeetCode profile: {exc}")
    except Exception as exc:
        return error(f"Unexpected error while fetching LeetCode profile: {exc}")

    status_code = response.status_code
    if status_code == 404:
        return error("LeetCode profile not found (404).")
    if 500 <= status_code < 600:
        return error(f"LeetCode returned a server error ({status_code}).")
    if status_code != 200:
        return error(f"LeetCode returned unexpected status code {status_code}.")

    html = response.text
    soup = BeautifulSoup(html, "html.parser")

    try:
        rank = _extract_contest_rank(soup)
    except ValueError as exc:
        return error(str(exc))
    except Exception as exc:
        return error(f"Could not parse LeetCode contest rank: {exc}")

    data: Dict[str, Any] = {"LC_Global_Contest_Rank": rank}
    return success(data, message="LeetCode contest rank parsed successfully.")


def _normalize_leetcode_url(raw_url: str) -> str:
    """Validate and normalise a LeetCode profile URL."""
    text = (raw_url or "").strip()
    if not text:
        raise ValueError("Empty LeetCode URL.")

    # Drop fragments and query parameters.
    for sep in ("#", "?"):
        if sep in text:
            text = text.split(sep, 1)[0]

    # Ensure scheme is present.
    lower = text.lower()
    if not lower.startswith(("http://", "https://")):
        text = "https://" + text.lstrip("/")
        lower = text.lower()

    if "leetcode.com" not in lower:
        raise ValueError("URL does not point to LeetCode.")

    # Require a non-empty path segment after domain.
    # Handles common patterns like /u/<user>/ or /profile/<user>/
    path_match = re.search(r"leetcode\.com/(u|profile)/[^/]+", lower)
    if not path_match:
        # As a weaker fallback, require at least some path after the domain.
        if not re.search(r"leetcode\.com/[^/]+", lower):
            raise ValueError("URL does not appear to be a LeetCode user profile.")

    return text.rstrip("/")


def _extract_contest_rank(soup: BeautifulSoup) -> int:
    """
    Extract the global contest rank from the LeetCode profile page.

    Tries multiple strategies:
      1. Parse embedded JSON (e.g. __NEXT_DATA__ script) for ranking fields.
      2. Look for textual markers like "Global Ranking" or "Contest Ranking"
         and extract nearby numbers.
    Raises:
      ValueError if a contest rank cannot be determined or is not available.
    """
    # Strategy 1: Embedded JSON data.
    rank = _extract_rank_from_next_data(soup)
    if rank is not None:
        return rank

    # Strategy 2: Textual markers in HTML.
    rank = _extract_rank_from_text(soup)
    if rank is not None:
        return rank

    raise ValueError("global contest rank not available")


def _extract_rank_from_next_data(soup: BeautifulSoup) -> Optional[int]:
    """Attempt to find a ranking integer within LeetCode's embedded JSON."""
    script = soup.find("script", id="__NEXT_DATA__", type="application/json")
    if not script or not script.string:
        return None

    try:
        data = json.loads(script.string)
    except json.JSONDecodeError:
        return None

    return _find_rank_in_json(data)


def _find_rank_in_json(node: Any) -> Optional[int]:
    """
    Recursively search a JSON-like structure for ranking fields.

    Looks for keys containing 'rank' or 'ranking' whose values are integers.
    Returns the first positive integer found.
    """
    if isinstance(node, dict):
        for key, value in node.items():
            key_lower = str(key).lower()
            if ("rank" in key_lower or "ranking" in key_lower) and isinstance(
                value, int
            ):
                if value > 0:
                    return value
            found = _find_rank_in_json(value)
            if isinstance(found, int) and found > 0:
                return found
    elif isinstance(node, list):
        for item in node:
            found = _find_rank_in_json(item)
            if isinstance(found, int) and found > 0:
                return found
    return None


def _extract_rank_from_text(soup: BeautifulSoup) -> Optional[int]:
    """
    Look for textual indicators of global contest rank in the HTML.

    Searches for phrases like "Global Ranking" or "Contest Ranking" and then
    extracts numeric values in the surrounding text.
    """
    patterns = [
        re.compile(r"global ranking", re.IGNORECASE),
        re.compile(r"contest ranking", re.IGNORECASE),
        re.compile(r"ranking", re.IGNORECASE),
    ]

    candidate_texts = []

    for pattern in patterns:
        for node in soup.find_all(string=pattern):
            text = node.parent.get_text(" ", strip=True) if node.parent else str(node)
            if text:
                candidate_texts.append(text)

    # Fallback: search entire text content.
    if not candidate_texts:
        full_text = soup.get_text(" ", strip=True)
        if full_text:
            candidate_texts.append(full_text)

    for text in candidate_texts:
        match = re.search(r"([#]?\s*(\d[\d,]*))", text)
        if not match:
            continue
        number_part = match.group(2) or match.group(1)
        cleaned = number_part.replace("#", "").replace(",", "").strip()
        try:
            value = int(cleaned)
            if value > 0:
                return value
        except ValueError:
            continue

    return None