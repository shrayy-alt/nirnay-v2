"""Canonical content hashing and Beta-binomial source reliability enrichment."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def _compute_content_hash(content: Any) -> str:
    """Compute a deterministic SHA-256 hex digest for JSON-serializable content."""
    canonical = json.dumps(content, sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _compute_source_reliability(
    source_name: str, sources: dict[str, dict[str, Any]]
) -> float:
    """Compute Beta mean reliability alpha / (alpha + beta), defaulting to 0.5."""
    source_info = sources.get(source_name)
    if not source_info:
        return 0.5
    alpha = float(source_info.get("alpha", 0.0))
    beta = float(source_info.get("beta", 0.0))
    total = alpha + beta
    if total <= 0:
        return 0.5
    return round(alpha / total, 6)


def enrich_provenance(
    evidence_records: list[dict[str, Any]],
    sources: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return new evidence dicts enriched with SHA-256 content_hash and source_reliability."""
    enriched: list[dict[str, Any]] = []
    for record in evidence_records:
        item = dict(record)
        source_name = str(item.get("source_name") or item.get("source") or "")
        item["content_hash"] = _compute_content_hash(item.get("content"))
        item["source_reliability"] = _compute_source_reliability(source_name, sources)
        enriched.append(item)
    return enriched
