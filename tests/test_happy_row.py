from __future__ import annotations

from typing import Dict

import pytest

from enrich.aggregator import ResultAggregator
from platforms import registry
from platforms.base import FetchContext, FetchResult, success


def test_happy_row_all_platforms_success(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    A single valid row should flow cleanly through registry, mocked fetchers,
    aggregation, and summary generation when all platforms succeed.
    """
    total_rows = 1
    aggregator = ResultAggregator(total_rows=total_rows)

    expected_data_by_platform: Dict[str, Dict[str, object]] = {
        "github": {"GH_Public_Repos": 12, "GH_Commits_12mo": 340},
        "leetcode": {"LC_Global_Contest_Rank": 12456},
        "codeforces": {"CF_Rating": 1520},
        "codechef": {"CC_Rating": 4},
    }

    merged_fields: Dict[str, object] = {}

    for platform in sorted(expected_data_by_platform.keys()):
        data = expected_data_by_platform[platform]

        def make_fetcher(return_data: Dict[str, object]):
            def _fetch(context: FetchContext) -> FetchResult:
                return success(return_data)

            return _fetch

        fake_fetcher = make_fetcher(data)

        # Monkeypatch the registry to use our fake fetcher instead of real scrapers.
        monkeypatch.setitem(registry.PLATFORM_REGISTRY, platform, fake_fetcher)

        context = FetchContext(
            row_id=1,
            rollno="ROLL001",
            url=f"https://example.com/{platform}",
        )

        result = fake_fetcher(context)
        aggregator.record(platform, context.row_id, result)

        fields = aggregator.extract_enriched_fields(platform, result)
        merged_fields.update(fields)

    summary = aggregator.build_summary()

    expected_keys = {
        "GH_Public_Repos",
        "GH_Commits_12mo",
        "LC_Global_Contest_Rank",
        "CF_Rating",
        "CC_Rating",
    }
    assert set(merged_fields.keys()) == expected_keys

    assert summary["total_rows"] == total_rows

    platforms_summary = summary["platforms"]
    for platform in sorted(expected_data_by_platform.keys()):
        stats = platforms_summary[platform]
        assert stats["success_rate"] == 1.0
        assert stats["success_count"] == 1
        assert stats["error_count"] == 0
        assert stats["skipped_count"] == 0