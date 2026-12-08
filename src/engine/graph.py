"""NetworkX directed evidence graph builder."""

from __future__ import annotations

from typing import Any

import networkx as nx


def _ensure_evidence_node(graph: nx.DiGraph, evidence_id: str) -> None:
    if evidence_id not in graph:
        graph.add_node(
            evidence_id,
            id=evidence_id,
            node_type="evidence",
            label=evidence_id,
        )


def build_evidence_graph(
    evidence: list[dict[str, Any]],
    claims: list[dict[str, Any]],
    conflicts: list[dict[str, Any]],
    policy_checks: list[dict[str, Any]],
    final_decision: str,
) -> dict[str, list[dict[str, Any]]]:
    """Build a directed evidence graph with typed nodes and relations."""
    graph = nx.DiGraph()

    decision_id = f"DECISION:{final_decision}"
    graph.add_node(
        decision_id,
        id=decision_id,
        node_type="decision",
        label=final_decision,
    )

    for idx, item in enumerate(evidence, start=1):
        ev_id = str(item.get("evidence_id") or item.get("id") or f"EV-{idx}")
        ev_type = item.get("evidence_type") or item.get("source_type") or "evidence"
        ev_source = item.get("source_name") or item.get("source") or ""
        label = f"{ev_id} ({ev_source}: {ev_type})" if ev_source else f"{ev_id} ({ev_type})"
        graph.add_node(
            ev_id,
            id=ev_id,
            node_type="evidence",
            label=label,
        )

    for idx, claim in enumerate(claims, start=1):
        claim_id = str(claim.get("claim_id") or claim.get("id") or f"C{idx}")
        statement = str(claim.get("statement") or claim.get("text") or claim_id)
        stance = str(claim.get("stance") or "supports").lower()
        relation = "contradicts" if stance == "contradicts" else "supports"

        graph.add_node(
            claim_id,
            id=claim_id,
            node_type="claim",
            label=statement,
        )
        ev_id = claim.get("evidence_id")
        if ev_id:
            ev_id_str = str(ev_id)
            _ensure_evidence_node(graph, ev_id_str)
            graph.add_edge(ev_id_str, claim_id, relation=relation)
        graph.add_edge(claim_id, decision_id, relation=relation)

    for conflict in conflicts:
        ev_a = conflict.get("evidence_a") or conflict.get("source_a")
        ev_b = conflict.get("evidence_b") or conflict.get("source_b")
        if not (ev_a and ev_b):
            ev_ids = conflict.get("evidence_ids") or []
            if len(ev_ids) >= 2:
                ev_a, ev_b = ev_ids[0], ev_ids[1]
        if ev_a and ev_b:
            ev_a_str, ev_b_str = str(ev_a), str(ev_b)
            _ensure_evidence_node(graph, ev_a_str)
            _ensure_evidence_node(graph, ev_b_str)
            graph.add_edge(ev_a_str, ev_b_str, relation="contradicts")

    for idx, policy in enumerate(policy_checks, start=1):
        pol_id = str(policy.get("policy_id") or policy.get("id") or f"POL-{idx}")
        pol_name = str(policy.get("name") or pol_id)
        graph.add_node(
            pol_id,
            id=pol_id,
            node_type="policy",
            label=pol_name,
        )
        graph.add_edge(decision_id, pol_id, relation="requires")
        for ev_id in policy.get("evidence_ids") or []:
            ev_id_str = str(ev_id)
            _ensure_evidence_node(graph, ev_id_str)
            graph.add_edge(pol_id, ev_id_str, relation="requires")

    nodes = [dict(data) for _, data in graph.nodes(data=True)]
    edges = [
        {"source": u, "target": v, "relation": data["relation"]}
        for u, v, data in graph.edges(data=True)
    ]
    return {"nodes": nodes, "edges": edges}
