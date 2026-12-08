"""Deterministic error attribution engine for resolved decision traces."""

from __future__ import annotations

from typing import Any


def _cited_evidence_items(trace: dict[str, Any]) -> list[dict[str, Any]]:
    """Return evidence items cited in reasoning_path, or all evidence if none cited."""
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


def _first_numeric(content: dict[str, Any], keys: tuple[str, ...]) -> float | None:
    """Return the first non-boolean numeric value for any key in keys."""
    for key in keys:
        val = content.get(key)
        if val is None or isinstance(val, bool):
            continue
        try:
            return float(val)
        except (TypeError, ValueError):
            continue
    return None


def _has_borderline_metrics(evidence: list[dict[str, Any]]) -> bool:
    """Detect borderline credit/DTI metrics that passed policy but carry risk."""
    for ev in evidence:
        content = ev.get("content") or {}
        dti = _first_numeric(content, ("dti", "debt_to_income"))
        if dti is not None and dti > 0.40:
            return True
        score = _first_numeric(content, ("score", "credit_score"))
        if score is not None and score < 680:
            return True
    return False


def attribute_error(trace: dict[str, Any], actual_outcome: str) -> dict[str, str] | None:
    """Assign a single primary error category in strict priority order when wrong."""
    predicted = trace.get("predicted_outcome")
    if predicted == actual_outcome:
        return None

    conflicts = trace.get("conflicts") or []
    decision = str(trace.get("decision") or "")
    missing_info = trace.get("missing_info") or []
    evidence = trace.get("evidence") or []

    # 1. ignored_conflict
    if conflicts and decision in ("APPROVE", "REJECT"):
        return {
            "category": "ignored_conflict",
            "explanation": (
                f"{len(conflicts)} conflict(s) existed, yet the case was finalized "
                f"as {decision} without human escalation."
            ),
        }

    # 2. missing_information
    if missing_info:
        return {
            "category": "missing_information",
            "explanation": (
                f"Decision was made with missing required information: "
                f"{', '.join(str(m) for m in missing_info)}."
            ),
        }

    # 3. unreliable_source
    cited_items = _cited_evidence_items(trace)
    low_rel = [
        ev
        for ev in cited_items
        if ev.get("source_reliability") is not None
        and float(ev["source_reliability"]) < 0.60
    ]
    if low_rel:
        names = ", ".join(
            str(ev.get("source_name") or ev.get("evidence_id") or "unknown")
            for ev in low_rel
        )
        return {
            "category": "unreliable_source",
            "explanation": (
                f"Supporting source(s) had reliability below 0.60 ({names})."
            ),
        }

    # 4. overconfidence
    uncertainty = trace.get("uncertainty") or {}
    llm_stated = float(uncertainty.get("llm_stated", 0.0))
    final_conf = float(uncertainty.get("final_confidence", 0.0))
    if (llm_stated - final_conf) > 0.20 or final_conf >= 0.75:
        return {
            "category": "overconfidence",
            "explanation": (
                f"Predicted '{predicted}' with high confidence "
                f"(final={final_conf:.2f}, llm_stated={llm_stated:.2f}), "
                f"but actual outcome was '{actual_outcome}'."
            ),
        }

    # 5. policy_gap
    policy_checks = trace.get("policy_checks") or []
    all_policies_passed = all(bool(p.get("passed", True)) for p in policy_checks)
    if all_policies_passed and _has_borderline_metrics(evidence):
        return {
            "category": "policy_gap",
            "explanation": (
                "All policy rules passed, but borderline financial metrics "
                "(DTI > 0.40 or credit score < 680) preceded an incorrect outcome."
            ),
        }

    # 6. reasoning_error
    if evidence and not conflicts:
        return {
            "category": "reasoning_error",
            "explanation": (
                "Evidence was complete, reliable, and conflict-free, "
                f"yet reasoning predicted '{predicted}' instead of '{actual_outcome}'."
            ),
        }

    # 7. unforeseeable
    return {
        "category": "unforeseeable",
        "explanation": (
            f"Outcome '{actual_outcome}' diverged from '{predicted}' "
            "despite no single identifiable attribution trigger."
        ),
    }
