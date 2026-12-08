"""Deterministic required-evidence checklist checker."""

from __future__ import annotations

from typing import Any


def detect_missing_info(
    evidence: list[dict[str, Any]],
    required_types: list[str],
    penalty_per_item: float = 0.30,
) -> list[dict[str, Any]]:
    """Return missing required evidence items with policy attribution and penalty."""
    present_types: set[str] = set()
    for item in evidence:
        ev_type = item.get("evidence_type")
        src_type = item.get("source_type")
        if ev_type:
            present_types.add(str(ev_type))
        if src_type:
            present_types.add(str(src_type))

    missing: list[dict[str, Any]] = []
    for req_type in required_types:
        if req_type not in present_types:
            missing.append(
                {
                    "source_type": req_type,
                    "evidence_type": req_type,
                    "required_by_policy": "POL-MISSING-INFO",
                    "penalty": penalty_per_item,
                    "message": f"Missing required evidence: {req_type}.",
                }
            )
    return missing
