"""Deterministic contradiction detector across evidence records."""

from __future__ import annotations

from typing import Any


def _evidence_id(item: dict[str, Any], idx: int) -> str:
    return str(item.get("evidence_id") or item.get("id") or f"EV-{idx}")


def _evidence_type(item: dict[str, Any]) -> str:
    return str(item.get("evidence_type") or item.get("source_type") or "")


def _first_number(content: dict[str, Any], keys: tuple[str, ...]) -> float | None:
    for key in keys:
        val = content.get(key)
        if val is not None:
            return float(val)
    return None


def detect_conflicts(
    evidence: list[dict[str, Any]], threshold: float = 0.20
) -> list[dict[str, Any]]:
    """Detect quantitative and categorical contradictions across evidence items."""
    conflicts: list[dict[str, Any]] = []
    indexed = [
        (_evidence_id(item, idx), _evidence_type(item), item.get("content") or {})
        for idx, item in enumerate(evidence, start=1)
    ]

    stated_records = [
        (ev_id, ev_type, content)
        for ev_id, ev_type, content in indexed
        if ev_type in ("stated_income", "applicant_stated")
    ]
    verified_income_specs = [
        (("bank_inflows", "bank_statements"), ("annual_inflow", "verified_annual_income")),
        (("income_proof",), ("itr_verified_income", "annual_income", "verified_annual_income")),
    ]

    # 1. Income mismatch checks
    for stated_id, _, stated_content in stated_records:
        stated_val = _first_number(
            stated_content, ("annual_income", "stated_annual_income")
        )
        if stated_val is None:
            continue

        for ev_id, ev_type, content in indexed:
            for type_names, value_keys in verified_income_specs:
                if ev_type not in type_names:
                    continue
                verified_val = _first_number(content, value_keys)
                if verified_val is None:
                    continue
                denom = max(abs(stated_val), abs(verified_val))
                if denom == 0:
                    continue
                rel_diff = abs(stated_val - verified_val) / denom
                if rel_diff > threshold:
                    severity = "high" if rel_diff > 0.30 else "medium"
                    penalty = 0.35 if severity == "high" else 0.15
                    conflicts.append(
                        {
                            "conflict_id": f"CONF-{len(conflicts) + 1:03d}",
                            "evidence_ids": [stated_id, ev_id],
                            "field": "annual_income",
                            "description": (
                                f"Stated annual income ({stated_val:,.0f}) differs from "
                                f"{ev_type} ({verified_val:,.0f}) by {rel_diff:.1%}."
                            ),
                            "severity": severity,
                            "penalty": penalty,
                        }
                    )

    # 2. Identity / KYC mismatch checks
    kyc_records = [
        (ev_id, content) for ev_id, ev_type, content in indexed if ev_type == "kyc"
    ]
    for kyc_id, kyc_content in kyc_records:
        status = str(kyc_content.get("status", "")).lower()
        if status == "verified":
            continue
        claims_verified = any(
            bool(c.get("kyc_verified") or c.get("identity_verified"))
            for _, _, c in stated_records
        )
        if claims_verified or status in ("mismatch", "failed", "rejected"):
            ev_ids = [stated_records[0][0], kyc_id] if stated_records else [kyc_id]
            conflicts.append(
                {
                    "conflict_id": f"CONF-{len(conflicts) + 1:03d}",
                    "evidence_ids": ev_ids,
                    "field": "kyc_status",
                    "description": f"KYC verification status is '{status or 'unverified'}'.",
                    "severity": "high",
                    "penalty": 0.35,
                }
            )

    # 3. Debt / Credit default contradiction checks
    credit_records = [
        (ev_id, content)
        for ev_id, ev_type, content in indexed
        if ev_type in ("credit_score", "credit_bureau")
    ]
    for credit_id, credit_content in credit_records:
        recent_defaults = credit_content.get("recent_defaults")
        if recent_defaults is None or float(recent_defaults) <= 0:
            continue
        for stated_id, _, stated_content in stated_records:
            declared_defaults = stated_content.get("declared_defaults")
            if declared_defaults is not None and float(declared_defaults) == 0:
                conflicts.append(
                    {
                        "conflict_id": f"CONF-{len(conflicts) + 1:03d}",
                        "evidence_ids": [stated_id, credit_id],
                        "field": "defaults",
                        "description": (
                            f"Credit bureau reports {recent_defaults} recent default(s) "
                            "while applicant declared 0."
                        ),
                        "severity": "high",
                        "penalty": 0.35,
                    }
                )

    return conflicts
