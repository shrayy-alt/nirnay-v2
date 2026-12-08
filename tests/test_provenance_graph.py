"""Tests for provenance hashing and NetworkX evidence graph construction."""

from __future__ import annotations

import hashlib
import json

from src.engine.graph import build_evidence_graph
from src.engine.provenance import enrich_provenance


def test_provenance_computes_deterministic_sha256_and_reliability() -> None:
    """Identical dicts produce identical content_hash regardless of key order, and reliability = alpha / (alpha + beta)."""
    sources = {
        "CreditBureau": {"alpha": 9.0, "beta": 1.0},
        "ZeroPrior": {"alpha": 0.0, "beta": 0.0},
    }
    records_a = [
        {
            "id": "EV-1",
            "source": "CreditBureau",
            "source_type": "credit_report",
            "retrieved_at": "2026-12-08T00:00:00Z",
            "content": {"score": 740, "active_loans": 2, "nested": {"b": 2, "a": 1}},
        }
    ]
    records_b = [
        {
            "evidence_id": "EV-1",
            "source_name": "CreditBureau",
            "evidence_type": "credit_report",
            "timestamp": "2026-12-08T00:00:00Z",
            "content": {"nested": {"a": 1, "b": 2}, "active_loans": 2, "score": 740},
        }
    ]
    records_fallback = [
        {
            "id": "EV-2",
            "source": "UnknownSource",
            "content": "raw text payload",
        },
        {
            "id": "EV-3",
            "source": "ZeroPrior",
            "content": {"status": "ok"},
        },
    ]

    enriched_a = enrich_provenance(records_a, sources)
    enriched_b = enrich_provenance(records_b, sources)
    enriched_fallback = enrich_provenance(records_fallback, sources)

    expected_hash = hashlib.sha256(
        json.dumps(
            {"score": 740, "active_loans": 2, "nested": {"b": 2, "a": 1}},
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()

    assert enriched_a[0]["content_hash"] == expected_hash
    assert enriched_b[0]["content_hash"] == expected_hash
    assert enriched_a[0]["source_reliability"] == 0.9
    assert enriched_b[0]["source_reliability"] == 0.9

    assert enriched_fallback[0]["source_reliability"] == 0.5
    assert enriched_fallback[1]["source_reliability"] == 0.5
    assert "content_hash" not in records_a[0]


def test_build_evidence_graph_contains_nodes_and_edges() -> None:
    """Graph includes evidence, claim, policy, decision nodes and supports, contradicts, requires edges."""
    evidence = [
        {
            "evidence_id": "EV-1",
            "source_name": "CreditBureau",
            "evidence_type": "credit_report",
            "content": {"credit_score": 740},
            "source_reliability": 0.9,
        },
        {
            "evidence_id": "EV-2",
            "source_name": "SelfDeclared",
            "evidence_type": "application_form",
            "content": {"monthly_income": 120000},
            "source_reliability": 0.5,
        },
        {
            "evidence_id": "EV-3",
            "source_name": "BankStatement",
            "evidence_type": "bank_statement",
            "content": {"monthly_income": 45000},
            "source_reliability": 0.95,
        },
    ]
    claims = [
        {
            "claim_id": "C1",
            "evidence_id": "EV-1",
            "statement": "Strong credit score of 740",
            "stance": "supports",
        },
        {
            "claim_id": "C2",
            "evidence_id": "EV-2",
            "statement": "Applicant declared 120k monthly income",
            "stance": "contradicts",
        },
    ]
    conflicts = [
        {
            "conflict_id": "CONF-1",
            "evidence_a": "EV-2",
            "evidence_b": "EV-3",
            "field": "monthly_income",
            "description": "Declared income differs from bank statement",
        }
    ]
    policy_checks = [
        {
            "policy_id": "POL-1",
            "name": "Minimum Credit Score",
            "passed": True,
            "evidence_ids": ["EV-1"],
        }
    ]

    graph = build_evidence_graph(
        evidence=evidence,
        claims=claims,
        conflicts=conflicts,
        policy_checks=policy_checks,
        final_decision="ESCALATE_TO_HUMAN",
    )

    assert set(graph.keys()) == {"nodes", "edges"}

    node_types = {node["node_type"] for node in graph["nodes"]}
    assert {"evidence", "claim", "policy", "decision"} <= node_types
    for node in graph["nodes"]:
        assert "id" in node
        assert "node_type" in node
        assert "label" in node

    relations = {edge["relation"] for edge in graph["edges"]}
    assert {"supports", "contradicts", "requires"} <= relations
    for edge in graph["edges"]:
        assert "source" in edge
        assert "target" in edge
        assert edge["relation"] in {"supports", "contradicts", "requires"}
