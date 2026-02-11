from __future__ import annotations

import re
from typing import Any, Dict

from bs4 import BeautifulSoup

from config import Config
from platforms.base import FetchContext, FetchResult, error, skipped, success
from utils.http import get_http_session, safe_get
from utils.retry import retry_with_backoff


def fetch(context: FetchContext) -> FetchResult:
    """
    Fetch GitHub public profile statistics for a candidate.

    This scraper extracts:
      - GH_Public_Repos: total number of public repositories.
      - GH_Commits_12mo: number of commits in the last 12 months based on the
        contributions calendar.
    """
    try:
        profile_url = _normalize_github_url(context.url)
    except ValueError:
        return skipped("invalid GitHub URL")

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
        return error(f"Network error while fetching GitHub profile: {exc}")
    except Exception as exc:
        return error(f"Unexpected error while fetching GitHub profile: {exc}")

    status_code = response.status_code
    if status_code == 404:
        return error("GitHub profile not found (404).")
    if 500 <= status_code < 600:
        return error(f"GitHub returned a server error ({status_code}).")
    if status_code != 200:
        return error(f"GitHub returned unexpected status code {status_code}.")

    html = response.text
    soup = BeautifulSoup(html, "html.parser")

    try:
        public_repos = _parse_public_repos(soup)
    except ValueError as exc:
        return error(str(exc))

    try:
        commits_12mo = _parse_commits_last_year(soup)
    except ValueError as exc:
        return error(str(exc))

    data: Dict[str, Any] = {
        "GH_Public_Repos": public_repos,
        "GH_Commits_12mo": commits_12mo,
    }
    return success(data, message="GitHub profile parsed successfully.")


def _normalize_github_url(raw_url: str) -> str:
    """Validate and normalise a GitHub profile URL."""
    text = (raw_url or "").strip()
    if not text:
        raise ValueError("Empty GitHub URL.")

    # Drop fragments and query parameters.
    for sep in ("#", "?"):
        if sep in text:
            text = text.split(sep, 1)[0]

    # Ensure scheme is present.
    lower = text.lower()
    if not lower.startswith(("http://", "https://")):
        text = "https://" + text.lstrip("/")
        lower = text.lower()

    if "github.com" not in lower:
        raise ValueError("URL does not point to GitHub.")

    # Require at least /username after github.com.
    if not re.search(r"github\.com/[^/]+", lower):
        raise ValueError("URL does not appear to be a GitHub user profile.")

    return text.rstrip("/")


def _parse_public_repos(soup: BeautifulSoup) -> int:
    """
    Parse the total public repositories count from the profile page.

    Tries to locate the "Repositories" tab and extract the numeric counter.
    Falls back to generic Counter elements if necessary.
    """
    texts = []

    # Primary strategy: "Repositories" tab link.
    for anchor in soup.find_all("a", href=re.compile(r"tab=repositories")):
        full_text = anchor.get_text(" ", strip=True)
        if full_text:
            texts.append(full_text)
        for span in anchor.find_all("span"):
            span_text = span.get_text(strip=True)
            if span_text:
                texts.append(span_text)

    # Fallback: any span with a Counter-like class.
    if not texts:
        for span in soup.find_all("span", class_=re.compile("Counter")):
            span_text = span.get_text(strip=True)
            if span_text:
                texts.append(span_text)

    for text in texts:
        match = re.search(r"(\d[\d,]*)", text)
        if match:
            value = match.group(1).replace(",", "")
            try:
                return int(value)
            except ValueError:
                continue

    raise ValueError(
        "Could not determine GitHub public repository count from profile page."
    )


def _parse_commits_last_year(soup: BeautifulSoup) -> int:
    """
    Parse the number of commits in the last 12 months from the contributions calendar.

    Sums the `data-count` values from contribution rects. If the calendar
    cannot be found, contributions are assumed to be hidden or unavailable.
    """
    rects = soup.find_all("rect", attrs={"data-count": True})
    if not rects:
        raise ValueError(
            "GitHub contributions calendar not found or contributions are hidden."
        )

    total_commits = 0
    for rect in rects:
        raw_count = rect.get("data-count")
        try:
            count = int(raw_count)
        except (TypeError, ValueError):
            continue
        total_commits += max(count, 0)

    return total_commits