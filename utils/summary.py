from __future__ import annotations

import json
from typing import Any, Dict, List


def build_summary(
    job_id: str,
    total_rows: int,
    duration_ms: int,
    logs: List[Any],
) -> Dict[str, Any]:
    """Build a summary dictionary for the enrichment job."""
    
    platform_stats: Dict[str, Dict[str, Any]] = {}
    
    for log in logs:
        platform = getattr(log, "platform", None) or log.get("platform", "unknown")
        status = getattr(log, "status", None) or log.get("status", "unknown")
        
        if platform not in platform_stats:
            platform_stats[platform] = {
                "success_count": 0,
                "error_count": 0,
                "skipped_count": 0,
                "sample_errors": [],
            }
        
        if status == "success":
            platform_stats[platform]["success_count"] += 1
        elif status == "error":
            platform_stats[platform]["error_count"] += 1
            message = getattr(log, "message", None) or log.get("message", "")
            if message and len(platform_stats[platform]["sample_errors"]) < 3:
                platform_stats[platform]["sample_errors"].append(message)
        else:
            platform_stats[platform]["skipped_count"] += 1
    
    # Calculate success rates
    for platform in platform_stats:
        total = (
            platform_stats[platform]["success_count"] +
            platform_stats[platform]["error_count"] +
            platform_stats[platform]["skipped_count"]
        )
        if total > 0:
            platform_stats[platform]["success_rate"] = round(
                platform_stats[platform]["success_count"] / total, 2
            )
        else:
            platform_stats[platform]["success_rate"] = 0.0
    
    return {
        "job_id": job_id,
        "total_rows": total_rows,
        "total_duration_ms": duration_ms,
        "platforms": platform_stats,
    }
