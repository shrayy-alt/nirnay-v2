"""Deterministic hard and soft policy evaluation engine."""

from __future__ import annotations

import json
from typing import Any


def _first_float(content: dict[str, Any], keys: tuple[str, ...]) -> float | None:
    """Return the first non-None numeric value for any key in keys."""
    for key in keys:
        val = content.get(key)
        if val is None or isinstance(val, bool):
            continue
        try:
            return float(val)
        except (TypeError, ValueError):
            continue
    return None


def _update_conservative(
    current: float | None, candidate: float | None, *, choose_min: bool
) -> float | None:
    if candidate is None:
        return current
    if current is None:
        return candidate
    return min(current, candidate) if choose_min else max(current, candidate)


def _extract_metrics(evidence: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract conservatively aggregated policy metrics and supporting evidence IDs."""
    metrics: dict[str, Any] = {
        "fraud_hit": False,
        "credit_score": None,
        "dti": None,
        "employment_months": None,
        "income_ratio_diff": None,
        "evidence_ids": {},
    }

    stated_incomes: list[float] = []
    verified_incomes: list[float] = []

    for idx, item in enumerate(evidence, start=1):
        ev_id = str(item.get("evidence_id") or item.get("id") or f"EV-{idx}")
        ev_type = str(item.get("evidence_type") or item.get("source_type") or "")
        content = item.get("content") or {}

        if ev_type in ("fraud_check", "fraud_watchlist"):
            hits = _first_float(content, ("watchlist_hits",)) or 0.0
            flagged = bool(content.get("flagged") or content.get("hit") or hits > 0)
            metrics["fraud_hit"] = metrics["fraud_hit"] or flagged
            metrics["evidence_ids"].setdefault("fraud_flag", []).append(ev_id)

        elif ev_type in ("credit_score", "credit_bureau"):
            score = _first_float(content, ("score", "credit_score"))
            dti = _first_float(content, ("dti", "debt_to_income"))
            metrics["credit_score"] = _update_conservative(
                metrics["credit_score"], score, choose_min=True
            )
            metrics["dti"] = _update_conservative(
                metrics["dti"], dti, choose_min=False
            )
            metrics["evidence_ids"].setdefault("credit", []).append(ev_id)

        elif ev_type in ("employment_status", "employment_registry"):
            months = _first_float(content, ("tenure_months", "employment_months"))
            metrics["employment_months"] = _update_conservative(
                metrics["employment_months"], months, choose_min=True
            )
            metrics["evidence_ids"].setdefault("employment", []).append(ev_id)

        elif ev_type in ("stated_income", "applicant_stated"):
            val = _first_float(content, ("annual_income", "stated_annual_income"))
            if val is not None:
                stated_incomes.append(val)
            metrics["evidence_ids"].setdefault("income", []).append(ev_id)

        elif ev_type in ("bank_inflows", "bank_statements"):
            val = _first_float(content, ("annual_inflow", "verified_annual_income"))
            if val is not None:
                verified_incomes.append(val)
            metrics["evidence_ids"].setdefault("income", []).append(ev_id)

        elif ev_type == "income_proof":
            val = _first_float(
                content,
                ("itr_verified_income", "annual_income", "verified_annual_income"),
            )
            if val is not None:
                verified_incomes.append(val)
            metrics["evidence_ids"].setdefault("income", []).append(ev_id)

    if stated_incomes and verified_incomes:
        diffs = []
        for stated in stated_incomes:
            for verified in verified_incomes:
                denom = max(abs(stated), abs(verified))
                diffs.append(abs(stated - verified) / denom if denom > 0 else 0.0)
        metrics["income_ratio_diff"] = max(diffs)

    return metrics


def _parse_threshold(policy: dict[str, Any]) -> dict[str, Any]:
    threshold = policy.get("threshold")
    if isinstance(threshold, dict):
        return threshold
    raw = policy.get("threshold_json")
    if isinstance(raw, str) and raw:
        return json.loads(raw)
    return {}


def _evaluate_single_policy(
    policy: dict[str, Any], metrics: dict[str, Any]
) -> tuple[dict[str, Any], str | None, float]:
    """Evaluate one policy rule and return (check_log, hard_override, soft_penalty)."""
    pol_id = str(policy.get("policy_id") or policy.get("id") or "POL-CUSTOM")
    name = str(policy.get("name") or pol_id)
    rule_type = str(policy.get("rule_type") or "")
    threshold = _parse_threshold(policy)

    explicit_action = policy.get("action")
    if explicit_action is not None:
        action = str(explicit_action)
        is_soft = action == "SOFT_PENALTY"
    else:
        is_soft = rule_type in ("credit_warn", "min_tenure")
        action = "SOFT_PENALTY" if is_soft else "REJECT"
    kind = "soft" if is_soft else "hard"

    passed = True
    details = "Policy check passed."
    ev_ids: list[str] = []

    if rule_type == "fraud_flag":
        ev_ids = metrics["evidence_ids"].get("fraud_flag", [])
        allow_flagged = bool(threshold.get("allow_flagged", False))
        if metrics["fraud_hit"] and not allow_flagged:
            passed = False
            details = "Applicant flagged on fraud/sanctions watchlist."

    elif rule_type == "min_credit_score":
        ev_ids = metrics["evidence_ids"].get("credit", [])
        min_score = float(threshold.get("min_score", 580))
        score = metrics["credit_score"]
        if score is not None and score < min_score:
            passed = False
            details = f"Credit score {score:.0f} is below minimum {min_score:.0f}."

    elif rule_type == "max_dti":
        ev_ids = metrics["evidence_ids"].get("credit", [])
        max_dti = float(threshold.get("max_dti", 0.55))
        dti = metrics["dti"]
        if dti is not None and dti > max_dti:
            passed = False
            details = f"Debt-to-income {dti:.2f} exceeds maximum {max_dti:.2f}."

    elif rule_type == "income_conflict":
        ev_ids = metrics["evidence_ids"].get("income", [])
        max_diff = float(threshold.get("max_ratio_diff", 0.25))
        diff = metrics["income_ratio_diff"]
        if diff is not None and diff > max_diff:
            passed = False
            details = f"Income discrepancy {diff:.1%} exceeds {max_diff:.1%}."

    elif rule_type == "credit_warn":
        ev_ids = metrics["evidence_ids"].get("credit", [])
        floor = float(threshold.get("min_score", 580))
        warn_below = float(threshold.get("warn_below", 660))
        score = metrics["credit_score"]
        if score is not None and floor <= score < warn_below:
            passed = False
            details = (
                f"Credit score {score:.0f} is in warning band "
                f"[{floor:.0f}, {warn_below:.0f})."
            )

    elif rule_type == "min_tenure":
        ev_ids = metrics["evidence_ids"].get("employment", [])
        min_months = float(threshold.get("min_months", 6))
        months = metrics["employment_months"]
        if months is not None and months < min_months:
            passed = False
            details = f"Employment tenure {months:.0f}m is below {min_months:.0f}m."

    elif rule_type == "min_confidence":
        details = "Deferred to calibrated confidence gate."

    hard_override: str | None = None
    soft_penalty = 0.0
    action_taken = "NONE"

    if not passed:
        if is_soft:
            default_pen = 0.10 if rule_type == "credit_warn" else 0.08
            soft_penalty = float(threshold.get("penalty", default_pen))
            action_taken = f"SOFT_PENALTY:{soft_penalty:.2f}"
        else:
            action_taken = action
            if action == "REJECT":
                hard_override = "REJECT"

    check = {
        "policy_id": pol_id,
        "name": name,
        "rule_type": kind,
        "passed": passed,
        "action_taken": action_taken,
        "details": details,
        "evidence_ids": ev_ids,
    }
    return check, hard_override, soft_penalty


_DEFAULT_SPEC_POLICIES: list[dict[str, Any]] = [
    {
        "policy_id": "POL-FRAUD",
        "name": "Fraud Watchlist Zero Tolerance",
        "rule_type": "fraud_flag",
        "threshold": {"allow_flagged": False},
        "action": "REJECT",
    },
    {
        "policy_id": "POL-CREDIT-FLOOR",
        "name": "Hard Credit Score Floor",
        "rule_type": "min_credit_score",
        "threshold": {"min_score": 580},
        "action": "REJECT",
    },
    {
        "policy_id": "POL-MAX-DTI",
        "name": "Hard Maximum DTI",
        "rule_type": "max_dti",
        "threshold": {"max_dti": 0.55},
        "action": "REJECT",
    },
    {
        "policy_id": "POL-CREDIT-WARN",
        "name": "Borderline Credit Score Warning",
        "rule_type": "credit_warn",
        "threshold": {"min_score": 580, "warn_below": 660, "penalty": 0.10},
        "action": "SOFT_PENALTY",
    },
    {
        "policy_id": "POL-TENURE",
        "name": "Short Employment Tenure Warning",
        "rule_type": "min_tenure",
        "threshold": {"min_months": 6, "penalty": 0.08},
        "action": "SOFT_PENALTY",
    },
]


def evaluate_policies(
    evidence: list[dict[str, Any]],
    policies: list[dict[str, Any]],
    proposed_decision: str,
) -> dict[str, Any]:
    """Evaluate hard and soft policy rules deterministically against evidence."""
    del proposed_decision  # Hard overrides apply regardless of LLM proposal.
    metrics = _extract_metrics(evidence)
    seen_rule_types = {str(p.get("rule_type") or "") for p in policies}

    effective_policies = list(policies)
    for default_pol in _DEFAULT_SPEC_POLICIES:
        if default_pol["rule_type"] not in seen_rule_types:
            effective_policies.append(default_pol)

    checks: list[dict[str, Any]] = []
    hard_override: str | None = None
    soft_penalty = 0.0

    for policy in effective_policies:
        check, override, penalty = _evaluate_single_policy(policy, metrics)
        checks.append(check)
        if override is not None:
            hard_override = override
        soft_penalty += penalty

    return {
        "checks": checks,
        "hard_override": hard_override,
        "soft_penalty": round(min(soft_penalty, 0.50), 4),
    }
