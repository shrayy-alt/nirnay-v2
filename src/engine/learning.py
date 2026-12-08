"""Beta reliability updates, Brier score, and 5-bin calibration learning."""

from __future__ import annotations

from typing import Any

BIN_RANGES: tuple[tuple[str, float, float], ...] = (
    ("0.0-0.2", 0.0, 0.2),
    ("0.2-0.4", 0.2, 0.4),
    ("0.4-0.6", 0.4, 0.6),
    ("0.6-0.8", 0.6, 0.8),
    ("0.8-1.0", 0.8, 1.0),
)


def _infer_evidence_signal(
    ev: dict[str, Any], predicted_outcome: str | None
) -> str:
    """Infer whether an evidence item points toward 'repaid' or 'defaulted'."""
    stance = str(ev.get("stance") or "").lower()
    if stance in ("contradicts", "opposes", "negative", "warning"):
        return "defaulted"
    if stance in ("supports", "positive"):
        return "repaid"

    ev_type = str(ev.get("evidence_type") or ev.get("source_type") or "").lower()
    content = ev.get("content") or {}

    if ev_type in ("fraud_check", "fraud_watchlist"):
        hits = float(content.get("watchlist_hits") or 0)
        flagged = bool(content.get("flagged") or content.get("hit") or hits > 0)
        return "defaulted" if flagged else "repaid"

    if ev_type in ("credit_score", "credit_bureau"):
        score = content.get("score") if content.get("score") is not None else content.get("credit_score")
        dti = content.get("dti") if content.get("dti") is not None else content.get("debt_to_income")
        if score is not None and float(score) < 650:
            return "defaulted"
        if dti is not None and float(dti) > 0.45:
            return "defaulted"
        return "repaid"

    if ev_type in ("employment_status", "employment_registry"):
        status = str(content.get("status") or "").lower()
        tenure = content.get("tenure_months") if content.get("tenure_months") is not None else content.get("employment_months")
        if status in ("unemployed", "terminated", "unverified"):
            return "defaulted"
        if tenure is not None and float(tenure) < 6:
            return "defaulted"
        return "repaid"

    if ev_type in ("stated_income", "applicant_stated", "bank_inflows", "income_proof"):
        for key in ("annual_income", "stated_annual_income", "annual_inflow", "itr_verified_income"):
            if key in content and content[key] is not None:
                return "defaulted" if float(content[key]) <= 0 else "repaid"
        return "repaid"

    return predicted_outcome if predicted_outcome in ("repaid", "defaulted") else "repaid"


def safe_float(val: Any, default: float = 0.0) -> float:
    """Convert val to float safely, returning default on None, bool, or non-numeric values."""
    if val is None or isinstance(val, bool):
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _clamp_01(val: float) -> float:
    """Clamp a float to the [0.0, 1.0] interval."""
    return max(0.0, min(1.0, val))


def cited_evidence_items(trace: dict[str, Any]) -> list[dict[str, Any]]:
    """Return evidence items cited by reasoning_path, or all evidence if none cited."""
    evidence = trace.get("evidence") or []
    cited_ids: set[str] = set()
    for step in trace.get("reasoning_path") or []:
        for ev_id in step.get("supporting_evidence") or []:
            cited_ids.add(str(ev_id))

    if not cited_ids:
        return evidence

    matched = [
        ev
        for ev in evidence
        if str(ev.get("evidence_id") or ev.get("id") or "") in cited_ids
    ]
    return matched or evidence


def update_source_reliabilities(
    trace: dict[str, Any],
    actual_outcome: str,
    sources: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Update Beta(alpha, beta) per cited source based on alignment with actual_outcome."""
    trace_id = str(trace.get("trace_id") or "unknown")
    predicted = trace.get("predicted_outcome")
    cited_items = cited_evidence_items(trace)

    seen_sources: set[str] = set()
    updates: list[dict[str, Any]] = []

    for ev in cited_items:
        source_name = str(ev.get("source_name") or "")
        if not source_name or source_name in seen_sources or source_name not in sources:
            continue
        seen_sources.add(source_name)

        src = sources[source_name]
        before_alpha = safe_float(src.get("alpha"), 1.0)
        before_beta = safe_float(src.get("beta"), 1.0)
        before_total = before_alpha + before_beta
        before_rel = (before_alpha / before_total) if before_total > 0 else 0.5

        signal = _infer_evidence_signal(ev, predicted)
        aligned = signal == actual_outcome

        after_alpha = before_alpha + (1.0 if aligned else 0.0)
        after_beta = before_beta + (0.0 if aligned else 1.0)
        after_total = after_alpha + after_beta
        after_rel = (after_alpha / after_total) if after_total > 0 else 0.5

        updates.append(
            {
                "source_name": source_name,
                "aligned": aligned,
                "before_alpha": before_alpha,
                "before_beta": before_beta,
                "alpha": after_alpha,
                "beta": after_beta,
                "before_reliability": round(before_rel, 6),
                "after_reliability": round(after_rel, 6),
                "reason": (
                    f"Trace {trace_id}: {'aligned' if aligned else 'misaligned'} "
                    f"with actual outcome '{actual_outcome}'"
                ),
            }
        )

    return updates


def compute_brier_score(resolved_traces: list[dict[str, Any]]) -> float:
    """Compute overall Brier score (1/N) * sum((p_i - y_i)^2) for resolved traces."""
    resolved = [t for t in resolved_traces if t.get("actual_outcome") is not None]
    if not resolved:
        return 0.0

    total = 0.0
    for trace in resolved:
        p = _clamp_01(safe_float((trace.get("uncertainty") or {}).get("final_confidence"), 0.0))
        y = 1.0 if trace.get("predicted_outcome") == trace.get("actual_outcome") else 0.0
        total += (p - y) ** 2
    return round(total / len(resolved), 6)


def recompute_calibration_bins(resolved_traces: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Recompute the 5-bin calibration table compatible with NirnayRepository."""
    resolved = [t for t in resolved_traces if t.get("actual_outcome") is not None]
    bins: list[dict[str, Any]] = []

    def _trace_conf(trace: dict[str, Any]) -> float:
        return _clamp_01(safe_float((trace.get("uncertainty") or {}).get("final_confidence"), 0.0))

    for label, low, high in BIN_RANGES:
        members = [
            t
            for t in resolved
            if (low <= _trace_conf(t) < high) or (high == 1.0 and _trace_conf(t) == 1.0)
        ]
        count = len(members)
        if count == 0:
            midpoint = round((low + high) / 2.0, 4)
            bins.append(
                {
                    "bin_label": label,
                    "bin_low": low,
                    "bin_high": high,
                    "sample_count": 0,
                    "avg_confidence": midpoint,
                    "empirical_accuracy": midpoint,
                    "calibration_factor": 1.0,
                }
            )
            continue

        avg_conf = sum(_trace_conf(t) for t in members) / count
        correct = sum(
            1 for t in members if t.get("predicted_outcome") == t.get("actual_outcome")
        )
        emp_acc = correct / count
        cal_factor = emp_acc / avg_conf if avg_conf > 0 else 1.0

        bins.append(
            {
                "bin_label": label,
                "bin_low": low,
                "bin_high": high,
                "sample_count": count,
                "avg_confidence": round(avg_conf, 4),
                "empirical_accuracy": round(emp_acc, 4),
                "calibration_factor": round(cal_factor, 4),
            }
        )

    return bins
