"""Deterministic calibrated confidence calculation and decision escalation rule."""

from __future__ import annotations

from typing import Any


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def _lookup_calibration_factor(
    raw_confidence: float, calibration_bins: list[dict[str, Any]]
) -> float:
    """Look up smoothed calibration factor for raw_confidence from 5-bin table."""
    if not calibration_bins:
        return 1.0

    matched: dict[str, Any] | None = None
    for idx, entry in enumerate(calibration_bins):
        low = float(entry.get("bin_low", 0.0))
        high = float(entry.get("bin_high", 1.0))
        is_last = idx == len(calibration_bins) - 1
        if (low <= raw_confidence < high) or (is_last and low <= raw_confidence <= high):
            matched = entry
            break

    if matched is None:
        return 1.0

    if matched.get("calibration_factor") is not None:
        return _clamp(float(matched["calibration_factor"]), 0.5, 1.2)

    n = float(matched.get("sample_count", 0))
    bin_acc = float(matched.get("empirical_accuracy", 1.0))
    bin_conf = float(matched.get("avg_confidence", 1.0))
    smoothed = (bin_acc * n + 5.0) / (bin_conf * n + 5.0)
    return _clamp(smoothed, 0.5, 1.2)


def compute_confidence(
    evidence: list[dict[str, Any]],
    claims: list[dict[str, Any]],
    conflicts: list[dict[str, Any]],
    missing_info: list[dict[str, Any]],
    soft_policy_penalty: float,
    llm_stated: float,
    calibration_bins: list[dict[str, Any]],
) -> dict[str, float]:
    """Compute calibrated uncertainty breakdown and final_confidence."""
    if not claims:
        evidence_score = 0.0
    else:
        reliability_by_id: dict[str, float] = {}
        for idx, item in enumerate(evidence, start=1):
            ev_id = str(item.get("evidence_id") or item.get("id") or f"EV-{idx}")
            reliability_by_id[ev_id] = _clamp(
                float(item.get("source_reliability", 0.5)), 0.0, 1.0
            )

        weighted_support = 0.0
        for claim in claims:
            ev_id = str(claim.get("evidence_id") or "")
            rel = reliability_by_id.get(ev_id, 0.5)
            stance = str(claim.get("stance") or "supports").lower()
            if stance == "supports":
                weight = 1.0
            elif stance == "neutral":
                weight = 0.5
            else:
                weight = 0.0
            weighted_support += rel * weight

        raw_support = weighted_support / len(claims)
        effective_soft_penalty = _clamp(soft_policy_penalty, 0.0, 0.50)
        evidence_score = _clamp(raw_support * (1.0 - effective_soft_penalty), 0.0, 1.0)

    raw_conflict_penalty = 0.0
    for conflict in conflicts:
        if "penalty" in conflict and conflict["penalty"] is not None:
            raw_conflict_penalty += float(conflict["penalty"])
        else:
            severity = str(conflict.get("severity") or "medium").lower()
            raw_conflict_penalty += 0.35 if severity == "high" else 0.15
    conflict_penalty = _clamp(raw_conflict_penalty, 0.0, 0.85)

    raw_missing_penalty = 0.0
    for item in missing_info:
        if isinstance(item, dict) and item.get("penalty") is not None:
            raw_missing_penalty += float(item["penalty"])
        else:
            raw_missing_penalty += 0.30
    missing_penalty = _clamp(raw_missing_penalty, 0.0, 0.85)

    raw_uncalibrated = _clamp(
        evidence_score * (1.0 - conflict_penalty) * (1.0 - missing_penalty), 0.0, 1.0
    )
    calibration_factor = _lookup_calibration_factor(raw_uncalibrated, calibration_bins)
    final_confidence = _clamp(raw_uncalibrated * calibration_factor, 0.0, 1.0)

    return {
        "llm_stated": round(_clamp(llm_stated, 0.0, 1.0), 4),
        "evidence_score": round(evidence_score, 4),
        "conflict_penalty": round(conflict_penalty, 4),
        "missing_penalty": round(missing_penalty, 4),
        "calibration_factor": round(calibration_factor, 4),
        "final_confidence": round(final_confidence, 4),
    }


def decide_final_action(
    proposed_decision: str,
    hard_override: str | None,
    final_confidence: float,
    conflicts: list[dict[str, Any]],
    missing_info: list[Any],
    threshold: float = 0.65,
) -> str:
    """Apply deterministic policy overrides and escalation rules."""
    if hard_override:
        return str(hard_override)

    has_high_conflict = any(
        str(c.get("severity") or "").lower() == "high" for c in conflicts
    )
    if final_confidence < threshold or has_high_conflict or bool(missing_info):
        return "ESCALATE_TO_HUMAN"

    return proposed_decision
