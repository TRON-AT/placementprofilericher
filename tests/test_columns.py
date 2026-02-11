from __future__ import annotations

from typing import Dict, List

import pytest

from enrich.validator import InvalidHeaderError, normalize_headers


def test_exact_match_headers() -> None:
    """Headers that exactly match expected names should all be detected."""
    headers: List[str] = [
        "RollNo",
        "LeetCodeURL",
        "CodeforcesURL",
        "LinkedInURL",
        "GitHubURL",
    ]

    mapping: Dict[str, str] = dict(normalize_headers(headers))

    assert mapping["RollNo"] == "RollNo"
    assert mapping["LeetCodeURL"] == "LeetCodeURL"
    assert mapping["CodeforcesURL"] == "CodeforcesURL"
    assert mapping["LinkedInURL"] == "LinkedInURL"
    assert mapping["GitHubURL"] == "GitHubURL"


def test_case_insensitive_headers() -> None:
    """Header matching must be case-insensitive."""
    headers: List[str] = [
        "rollno",
        "LEETCODEurl",
        "codeFORCESurl",
        "linkedinURL",
        "gItHuBuRl",
    ]

    mapping: Dict[str, str] = dict(normalize_headers(headers))

    # Logical keys remain canonical; actual values preserve original headers.
    assert mapping["RollNo"] == "rollno"
    assert mapping["LeetCodeURL"] == "LEETCODEurl"
    assert mapping["CodeforcesURL"] == "codeFORCESurl"
    assert mapping["LinkedInURL"] == "linkedinURL"
    assert mapping["GitHubURL"] == "gItHuBuRl"


def test_headers_with_spaces_and_underscores() -> None:
    """Headers with spaces and underscores should still be normalised correctly."""
    headers: List[str] = [
        "Roll No",
        "LeetCode URL",
        "Codeforces Url",
        "LinkedIn Url",
        "GitHub_Url",
    ]

    mapping: Dict[str, str] = dict(normalize_headers(headers))

    assert mapping["RollNo"] == "Roll No"
    assert mapping["LeetCodeURL"] == "LeetCode URL"
    assert mapping["CodeforcesURL"] == "Codeforces Url"
    assert mapping["LinkedInURL"] == "LinkedIn Url"
    assert mapping["GitHubURL"] == "GitHub_Url"


def test_missing_required_platform_column_raises() -> None:
    """
    When no platform URL columns are present, header validation must fail fast.

    Only non-platform columns like RollNo and unrelated fields are provided.
    """
    headers: List[str] = ["RollNo", "Age", "Branch"]

    with pytest.raises(InvalidHeaderError):
        normalize_headers(headers)


def test_extra_irrelevant_columns_are_ignored() -> None:
    """Irrelevant columns should be ignored, not rejected."""
    headers: List[str] = [
        "RollNo",
        "LeetCodeURL",
        "CodeforcesURL",
        "LinkedInURL",
        "GitHubURL",
        "Age",
        "Branch",
        "Some Other Column",
    ]

    mapping: Dict[str, str] = dict(normalize_headers(headers))

    # Known logical keys must be present.
    for key in ["RollNo", "LeetCodeURL", "CodeforcesURL", "LinkedInURL", "GitHubURL"]:
        assert key in mapping

    # Irrelevant columns must not appear as logical keys.
    assert "Age" not in mapping
    assert "Branch" not in mapping
    assert "Some Other Column" not in mapping