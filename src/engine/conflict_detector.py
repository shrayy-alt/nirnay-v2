"""Deterministic contradiction detector across evidence records."""

from __future__ import annotations

from typing import Any

IndexedEvidence = list[tuple[str, str, dict[str, Any]]]


def _evidence_id(item: dict[str, Any], idx: int) -> str:
    return str(item.get("evidence_id") or item.get("id") or f"EV-{idx}")


def _evidence_type(item: dict[str, Any]) -> str:
    return str(item.get("evidence_type") or item.get("source_type") or "")


def _first_number(content: dict[str, Any], keys: tuple[str, ...]) -> float | None:
    for key in keys:
        val = content.get(key)
        if val is None or isinstance(val, bool):
            continue
        try:
            return float(val)
        except (TypeError, ValueError):
            continue
    return None


def _build_conflict(
    index: int,
    evidence_ids: list[str],
    field: str,
    description: str,
    severity: str,
    penalty: float,
) -> dict[str, Any]:
    return {
        "conflict_id": f"CONF-{index:03d}",
        "evidence_ids": evidence_ids,
        "field": field,
        "description": description,
        "severity": severity,
        "penalty": penalty,
    }


def _detect_income_conflicts(
    indexed: IndexedEvidence,
    stated_records: IndexedEvidence,
    threshold: float,
    start_index: int,
) -> list[dict[str, Any]]:
    verified_income_specs = [
        (("bank_inflows", "bank_statements"), ("annual_inflow", "verified_annual_income")),
        (("income_proof",), ("itr_verified_income", "annual_income", "verified_annual_income")),
    ]
    conflicts: list[dict[str, Any]] = []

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
                        _build_conflict(
                            index=start_index + len(conflicts),
                            evidence_ids=[stated_id, ev_id],
                            field="annual_income",
                            description=(
                                f"Stated annual income ({stated_val:,.0f}) differs from "
                                f"{ev_type} ({verified_val:,.0f}) by {rel_diff:.1%}."
                            ),
                            severity=severity,
                            penalty=penalty,
                        )
                    )
    return conflicts


def _detect_kyc_conflicts(
    indexed: IndexedEvidence,
    stated_records: IndexedEvidence,
    start_index: int,
) -> list[dict[str, Any]]:
    conflicts: list[dict[str, Any]] = []
    claiming_stated_ids = [
        ev_id
        for ev_id, _, content in stated_records
        if bool(content.get("kyc_verified") or content.get("identity_verified"))
    ]

    for kyc_id, ev_type, kyc_content in indexed:
        if ev_type != "kyc":
            continue
        status = str(kyc_content.get("status", "")).lower()
        if status == "verified":
            continue
        if claiming_stated_ids:
            ev_ids = [*claiming_stated_ids, kyc_id]
        elif status in ("mismatch", "failed", "rejected"):
            ev_ids = [kyc_id]
        else:
            continue

        conflicts.append(
            _build_conflict(
                index=start_index + len(conflicts),
                evidence_ids=ev_ids,
                field="kyc_status",
                description=f"KYC verification status is '{status or 'unverified'}'.",
                severity="high",
                penalty=0.35,
            )
        )
    return conflicts


def _detect_default_conflicts(
    indexed: IndexedEvidence,
    stated_records: IndexedEvidence,
    start_index: int,
) -> list[dict[str, Any]]:
    conflicts: list[dict[str, Any]] = []
    for credit_id, ev_type, credit_content in indexed:
        if ev_type not in ("credit_score", "credit_bureau"):
            continue
        recent_defaults = _first_number(credit_content, ("recent_defaults",))
        if recent_defaults is None or recent_defaults <= 0:
            continue
        for stated_id, _, stated_content in stated_records:
            declared_defaults = _first_number(stated_content, ("declared_defaults",))
            if declared_defaults is not None and declared_defaults == 0:
                conflicts.append(
                    _build_conflict(
                        index=start_index + len(conflicts),
                        evidence_ids=[stated_id, credit_id],
                        field="defaults",
                        description=(
                            f"Credit bureau reports {int(recent_defaults)} recent default(s) "
                            "while applicant declared 0."
                        ),
                        severity="high",
                        penalty=0.35,
                    )
                )
    return conflicts


def detect_conflicts(
    evidence: list[dict[str, Any]], threshold: float = 0.20
) -> list[dict[str, Any]]:
    """Detect quantitative and categorical contradictions across evidence items."""
    indexed: IndexedEvidence = [
        (_evidence_id(item, idx), _evidence_type(item), item.get("content") or {})
        for idx, item in enumerate(evidence, start=1)
    ]
    stated_records = [
        rec for rec in indexed if rec[1] in ("stated_income", "applicant_stated")
    ]

    conflicts: list[dict[str, Any]] = []
    conflicts.extend(
        _detect_income_conflicts(indexed, stated_records, threshold, start_index=1)
    )
    conflicts.extend(
        _detect_kyc_conflicts(indexed, stated_records, start_index=len(conflicts) + 1)
    )
    conflicts.extend(
        _detect_default_conflicts(
            indexed, stated_records, start_index=len(conflicts) + 1
        )
    )
    return conflicts
