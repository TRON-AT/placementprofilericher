from __future__ import annotations

import re
from typing import Any, Dict, Optional, Tuple

from bs4 import BeautifulSoup

from config import Config
from platforms.base import FetchContext, FetchResult, error, skipped, success
from utils.http import get_http_session, safe_get
from utils.retry import retry_with_backoff


def fetch(context: FetchContext) -> FetchResult:
    """
    Fetch public Codeforces profile data for a candidate.

    This scraper extracts:
      - CF_Current_Rating: current Codeforces rating (integer)
      - CF_Max_Rating: maximum historical rating (integer)
      - CF_Rank: textual rank title (e.g. pupil, expert), lowercased

    It relies only on publicly visible HTML and does not use private APIs,
    authentication, or Selenium.
    """
    try:
        profile_url = _normalize_codeforces_url(context.url)
    except ValueError:
        return skipped("invalid Codeforces URL")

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
        return error(f"Network error while fetching Codeforces profile: {exc}")
    except Exception as exc:
        return error(f"Unexpected error while fetching Codeforces profile: {exc}")

    status_code = response.status_code
    if status_code == 404:
        return error("Codeforces profile not found (404).")
    if 500 <= status_code < 600:
        return error(f"Codeforces returned a server error ({status_code}).")
    if status_code != 200:
        return error(f"Codeforces returned unexpected status code {status_code}.")

    html = response.text
    soup = BeautifulSoup(html, "html.parser")

    data: Dict[str, Any] = {}

    try:
        current_rating, max_rating = _parse_ratings(soup)
        if current_rating is not None:
            data["CF_Current_Rating"] = current_rating
        if max_rating is not None:
            data["CF_Max_Rating"] = max_rating
    except Exception:
        # Parsing errors should not crash the scraper; partial data is allowed.
        pass

    try:
        rank_title = _parse_rank_title(soup)
        if rank_title is not None:
            data["CF_Rank"] = rank_title
    except Exception:
        # Rank parsing failures are non-fatal; we may still have rating data.
        pass

    if not data:
        return error("unable to extract Codeforces profile data")

    return success(data, message="Codeforces profile parsed successfully.")


def _normalize_codeforces_url(raw_url: str) -> str:
    """Validate and normalise a Codeforces profile URL."""
    text = (raw_url or "").strip()
    if not text:
        raise ValueError("Empty Codeforces URL.")

    # Drop fragments and query parameters.
    for sep in ("#", "?"):
        if sep in text:
            text = text.split(sep, 1)[0]

    lower = text.lower()
    if not lower.startswith(("http://", "https://")):
        text = "https://" + text.lstrip("/")
        lower = text.lower()

    if "codeforces.com" not in lower:
        raise ValueError("URL does not point to Codeforces.")

    # Require /profile/<handle> pattern.
    if not re.search(r"codeforces\.com/profile/[^/]+", lower):
        raise ValueError("URL does not appear to be a Codeforces profile URL.")

    return text.rstrip("/")


def _parse_ratings(soup: BeautifulSoup) -> Tuple[Optional[int], Optional[int]]:
    """
    Parse current and max ratings from the profile page.

    Attempts multiple strategies:
      - Look for 'Rating:' text containing both current and max values.
      - Fallback to generic numeric extraction near 'Rating' labels.
    """
    candidate_texts = []

    # Strategy 1: Look for elements containing "Rating".
    for node in soup.find_all(string=re.compile(r"Rating", re.IGNORECASE)):
        parent_text = node.parent.get_text(" ", strip=True) if node.parent else str(
            node
        )
        if parent_text:
            candidate_texts.append(parent_text)

    # Fallback: entire page text if nothing specific found.
    if not candidate_texts:
        full_text = soup.get_text(" ", strip=True)
        if full_text:
            candidate_texts.append(full_text)

    current: Optional[int] = None
    maximum: Optional[int] = None

    rating_pattern = re.compile(r"Rating\s*[:\-]?\s*(\d[\d,]*)", re.IGNORECASE)
    max_pattern = re.compile(r"max\.?\s*(\d[\d,]*)", re.IGNORECASE)

    for text in candidate_texts:
        if current is None:
            m = rating_pattern.search(text)
            if m:
                current = _parse_int_safe(m.group(1))
        if maximum is None:
            m = max_pattern.search(text)
            if m:
                maximum = _parse_int_safe(m.group(1))
        if current is not None and maximum is not None:
            break

    return current, maximum


def _parse_rank_title(soup: BeautifulSoup) -> Optional[str]:
    """
    Parse the textual rank title from the profile page.

    Commonly represented by a colored span with a 'user-' prefixed class
    (e.g. user-blue, user-green, user-red). Falls back to searching for
    'Rank:' markers in text.
    """
    # Strategy 1: span with user-* class.
    for span in soup.find_all("span", class_=re.compile(r"user-", re.IGNORECASE)):
        text = span.get_text(strip=True)
        if text:
            return text.strip().lower()

    # Strategy 2: text around "Rank:" labels.
    rank_pattern = re.compile(r"Rank", re.IGNORECASE)
    candidate_texts = []
    for node in soup.find_all(string=rank_pattern):
        parent_text = node.parent.get_text(" ", strip=True) if node.parent else str(
            node
        )
        if parent_text:
            candidate_texts.append(parent_text)

    for text in candidate_texts:
        # Look for word characters near "Rank".
        m = re.search(r"Rank\s*[:\-]?\s*([A-Za-z ]+)", text)
        if m:
            rank = m.group(1).strip()
            if rank:
                return rank.lower()

    return None


def _parse_int_safe(raw: str) -> Optional[int]:
    """Parse an integer from a numeric string with commas, returning None on failure."""
    cleaned = raw.replace(",", "").strip()
    try:
        value = int(cleaned)
        return value if value >= 0 else None
    except ValueError:
        return None