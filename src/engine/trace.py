"""Decision trace builder and JSON Schema validator."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any
import uuid

import jsonschema

DEFAULT_SCHEMA_PATH = (
    Path(__file__).resolve().parents[2] / "schemas" / "decision_trace.schema.json"
)


def _normalize_missing_info(missing_info: list[Any]) -> list[str]:
    normalized: list[str] = []
    for item in missing_info:
        if isinstance(item, dict):
            val = (
                item.get("source_type")
                or item.get("evidence_type")
                or item.get("message")
                or str(item)
            )
            normalized.append(str(val))
        else:
            normalized.append(str(item))
    return normalized


def build_and_validate_trace(
    *,
    case_id: str,
    provider_used: str,
    evidence: list[dict[str, Any]],
    evidence_graph: dict[str, Any],
    reasoning_path: list[dict[str, Any]],
    conflicts: list[dict[str, Any]],
    missing_info: list[Any],
    policy_checks: list[dict[str, Any]],
    uncertainty: dict[str, Any],
    decision: str,
    predicted_outcome: str | None = None,
    actual_outcome: str | None = None,
    error_attribution: dict[str, Any] | None = None,
    trace_id: str | None = None,
    timestamp: str | None = None,
    schema_path: str | Path | None = None,
    extras: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Construct a decision trace and validate it against decision_trace.schema.json."""
    trace: dict[str, Any] = {
        "trace_id": trace_id or f"TRC-{uuid.uuid4().hex[:12].upper()}",
        "case_id": case_id,
        "timestamp": timestamp or datetime.now(timezone.utc).isoformat(),
        "provider_used": provider_used,
        "evidence": evidence,
        "evidence_graph": evidence_graph,
        "reasoning_path": reasoning_path,
        "conflicts": conflicts,
        "missing_info": _normalize_missing_info(missing_info),
        "policy_checks": policy_checks,
        "uncertainty": uncertainty,
        "decision": decision,
        "predicted_outcome": predicted_outcome,
        "actual_outcome": actual_outcome,
        "error_attribution": error_attribution,
    }
    if extras:
        for key, value in extras.items():
            if key not in trace:
                trace[key] = value

    resolved_path = Path(schema_path) if schema_path else DEFAULT_SCHEMA_PATH
    schema = json.loads(resolved_path.read_text(encoding="utf-8"))
    jsonschema.validate(instance=trace, schema=schema)
    return trace
