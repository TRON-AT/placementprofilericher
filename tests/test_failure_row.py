from __future__ import annotations

from typing import Dict

import pytest

from enrich.aggregator import ResultAggregator
from platforms import registry
from platforms.base import FetchContext, FetchResult, error, skipped, success


def test_failure_row_platform_errors_do_not_poison_others(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Verify that platform failures are isolated per platform and correctly
    reflected in the summary without breaking successful platforms.
    """
    total_rows = 1
    aggregator = ResultAggregator(total_rows=total_rows)

    def github_fetch(_: FetchContext) -> FetchResult:
        return success({"GH_Public_Repos": 8})

    def leetcode_fetch(_: FetchContext) -> FetchResult:
        return error("profile not found")

    def codeforces_fetch(_: FetchContext) -> FetchResult:
        return error("timeout")

    def codechef_fetch(_: FetchContext) -> FetchResult:
        return skipped("invalid url")

    fake_fetchers = {
        "github": github_fetch,
        "leetcode": leetcode_fetch,
        "codeforces": codeforces_fetch,
        "codechef": codechef_fetch,
    }

    for platform, fetcher in fake_fetchers.items():
        monkeypatch.setitem(registry.PLATFORM_REGISTRY, platform, fetcher)

    merged_fields: Dict[str, object] = {}

    for platform in sorted(fake_fetchers.keys()):
        fetcher = fake_fetchers[platform]
        context = FetchContext(
            row_id=1,
            rollno="ROLL001",
            url=f"https://example.com/{platform}",
        )

        result = fetcher(context)
        aggregator.record(platform, context.row_id, result)

        fields = aggregator.extract_enriched_fields(platform, result)
        merged_fields.update(fields)

    summary = aggregator.build_summary()
    platforms_summary = summary["platforms"]

    # Enriched data assertions
    assert merged_fields == {"GH_Public_Repos": 8}

    # Summary correctness
    assert summary["total_rows"] == total_rows

    # GitHub: success
    gh_stats = platforms_summary["github"]
    assert gh_stats["success_count"] == 1
    assert gh_stats["error_count"] == 0
    assert gh_stats["skipped_count"] == 0
    assert gh_stats["success_rate"] == 1.0

    # LeetCode: error
    lc_stats = platforms_summary["leetcode"]
    assert lc_stats["success_count"] == 0
    assert lc_stats["error_count"] == 1
    assert lc_stats["skipped_count"] == 0
    assert lc_stats["success_rate"] == 0.0
    assert "profile not found" in lc_stats["sample_errors"]

    # Codeforces: error
    cf_stats = platforms_summary["codeforces"]
    assert cf_stats["success_count"] == 0
    assert cf_stats["error_count"] == 1
    assert cf_stats["skipped_count"] == 0
    assert cf_stats["success_rate"] == 0.0

    # CodeChef: skipped
    cc_stats = platforms_summary["codechef"]
    assert cc_stats["success_count"] == 0
    assert cc_stats["error_count"] == 0
    assert cc_stats["skipped_count"] == 1
    assert cc_stats["success_rate"] == 0.0