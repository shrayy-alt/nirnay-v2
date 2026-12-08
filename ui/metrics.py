"""Read-only dashboard metrics aggregator over NirnayRepository."""

from __future__ import annotations

from collections import Counter
from typing import Any

from src.db.repository import NirnayRepository
from src.domains import get_domain_pack
from src.engine.learning import compute_brier_score, safe_float
from ui.format import brier_percent, relative_time
from ui.labels import value_label

CHECKLIST_LABELS: tuple[str, ...] = (
    "Evidence Identified",
    "Provenance Tracked",
    "Conflicts Checked",
    "Missing Info Checked",
    "Policy Checked",
    "Confidence Scored",
    "Decision Traced",
    "Outcome Recorded",
)

_VALID_WINDOWS = ("Last 50", "Last 100", "All")


def _trace_confidence(trace: dict[str, Any]) -> float:
    val = safe_float((trace.get("uncertainty") or {}).get("final_confidence"), 0.0)
    return max(0.0, min(1.0, val))


def _is_correct(trace: dict[str, Any]) -> bool:
    predicted = trace.get("predicted_outcome")
    actual = trace.get("actual_outcome")
    return predicted is not None and predicted == actual


def _chronological(traces: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        traces,
        key=lambda t: (str(t.get("timestamp") or ""), str(t.get("trace_id") or "")),
    )


def _most_recent_first(traces: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        traces,
        key=lambda t: (str(t.get("timestamp") or ""), str(t.get("trace_id") or "")),
        reverse=True,
    )


def _chunk_evenly(items: list[dict[str, Any]], max_chunks: int) -> list[list[dict[str, Any]]]:
    if not items:
        return []
    k = min(max_chunks, len(items))
    base, rem = divmod(len(items), k)
    chunks: list[list[dict[str, Any]]] = []
    idx = 0
    for i in range(k):
        size = base + (1 if i < rem else 0)
        chunks.append(items[idx : idx + size])
        idx += size
    return chunks


def _is_overridden(trace: dict[str, Any], overridden_trace_ids: set[str]) -> bool:
    trace_id = str(trace.get("trace_id") or "")
    if trace_id in overridden_trace_ids:
        return True
    hr = trace.get("human_review")
    if isinstance(hr, dict):
        return hr.get("action") == "overridden" or hr.get("status") == "overridden"
    return False


def _build_kpis(
    all_traces: list[dict[str, Any]],
    resolved: list[dict[str, Any]],
    domain: str = "loans",
    overridden_trace_ids: set[str] | None = None,
) -> dict[str, Any]:
    ordered_all = _chronological(all_traces)
    ordered_resolved = _chronological(resolved)
    overridden_ids = overridden_trace_ids or set()

    auto_decisions = (
        ("RECOMMENDED", "NOT_RECOMMENDED")
        if domain == "recruitment"
        else ("APPROVE", "REJECT")
    )

    decisions_audited = len(ordered_all)
    if decisions_audited > 0:
        avg_conf = sum(_trace_confidence(t) for t in ordered_all) / decisions_audited
        auto_count = sum(1 for t in ordered_all if t.get("decision") in auto_decisions)
        esc_count = decisions_audited - auto_count
        auto_share = auto_count / decisions_audited
        esc_share = esc_count / decisions_audited
        override_count = sum(1 for t in ordered_all if _is_overridden(t, overridden_ids))
        override_rate = override_count / decisions_audited
    else:
        avg_conf = 0.0
        auto_count = 0
        esc_count = 0
        auto_share = 0.0
        esc_share = 0.0
        override_count = 0
        override_rate = 0.0

    if decisions_audited >= 2:
        mid = decisions_audited // 2
        earlier_conf = sum(_trace_confidence(t) for t in ordered_all[:mid]) / mid
        recent_conf = sum(_trace_confidence(t) for t in ordered_all[mid:]) / (decisions_audited - mid)
        conf_delta = recent_conf - earlier_conf
    else:
        conf_delta = 0.0

    sparkline_points = [
        round(sum(_trace_confidence(t) for t in chunk) / len(chunk), 4)
        for chunk in _chunk_evenly(ordered_all, 12)
    ]

    total_resolved = len(ordered_resolved)
    if total_resolved > 0:
        pred_accuracy = sum(1 for t in ordered_resolved if _is_correct(t)) / total_resolved
    else:
        pred_accuracy = 0.0

    if total_resolved >= 2:
        mid_r = total_resolved // 2
        earlier_acc = sum(1 for t in ordered_resolved[:mid_r] if _is_correct(t)) / mid_r
        recent_acc = sum(1 for t in ordered_resolved[mid_r:] if _is_correct(t)) / (total_resolved - mid_r)
        acc_delta = recent_acc - earlier_acc
        brier_before = compute_brier_score(ordered_resolved[:mid_r])
    else:
        acc_delta = 0.0
        brier_before = compute_brier_score(ordered_resolved)

    brier_after = compute_brier_score(ordered_resolved)
    brier_note = f"{brier_percent(brier_before)} → {brier_percent(brier_after)}"

    return {
        "average_confidence": round(avg_conf, 4),
        "confidence_delta": round(conf_delta, 4),
        "sparkline_points": sparkline_points,
        "decisions_audited": decisions_audited,
        "auto_resolved_share": round(auto_share, 4),
        "escalated_share": round(esc_share, 4),
        "auto_resolved_count": auto_count,
        "escalated_count": esc_count,
        "prediction_accuracy": round(pred_accuracy, 4),
        "accuracy_delta": round(acc_delta, 4),
        "calibration_error": brier_after,
        "calibration_error_before": brier_before,
        "calibration_error_note": brier_note,
        "override_rate": round(override_rate, 4),
        "override_count": override_count,
    }


def _build_confidence_vs_reality(
    resolved: list[dict[str, Any]],
    window: str,
) -> dict[str, Any]:
    norm_window = window if window in _VALID_WINDOWS else "All"
    ordered = _chronological(resolved)
    if norm_window == "Last 50":
        sliced = ordered[-50:]
    elif norm_window == "Last 100":
        sliced = ordered[-100:]
    else:
        sliced = ordered

    batches: list[dict[str, Any]] = []
    for idx, chunk in enumerate(_chunk_evenly(sliced, 7), start=1):
        count = len(chunk)
        pred_conf = sum(_trace_confidence(t) for t in chunk) / count
        act_acc = sum(1 for t in chunk if _is_correct(t)) / count
        batches.append(
            {
                "batch_label": f"Batch {idx}",
                "predicted_confidence": round(pred_conf, 4),
                "actual_accuracy": round(act_acc, 4),
                "count": count,
            }
        )

    return {
        "window": norm_window,
        "batches": batches,
    }


def _build_audit_checklist(
    repo: NirnayRepository,
    case_map: dict[str, dict[str, Any]],
    selected_case_id: str | None,
    domain: str = "loans",
) -> dict[str, Any]:
    target_case_id = selected_case_id
    if not target_case_id and case_map:
        preferred = "CASE-E" if domain == "loans" else "REC-A"
        target_case_id = preferred if preferred in case_map else next(iter(case_map))

    if not target_case_id:
        return {
            "case_id": None,
            "completed_count": 0,
            "total_count": len(CHECKLIST_LABELS),
            "steps": [{"label": lbl, "status": "pending"} for lbl in CHECKLIST_LABELS],
        }

    trace = repo.get_latest_trace_for_case(target_case_id)
    evidence = repo.get_evidence_for_case(target_case_id)

    if trace is None and not evidence:
        return {
            "case_id": target_case_id,
            "completed_count": 0,
            "total_count": len(CHECKLIST_LABELS),
            "steps": [{"label": lbl, "status": "pending"} for lbl in CHECKLIST_LABELS],
        }

    done_flags = (
        bool(evidence) or bool(trace and trace.get("evidence")),
        bool(trace and trace.get("evidence_graph")),
        bool(trace is not None and "conflicts" in trace),
        bool(trace is not None and "missing_info" in trace),
        bool(trace is not None and "policy_checks" in trace),
        bool(trace is not None and trace.get("uncertainty")),
        bool(trace is not None and trace.get("decision")),
        bool(trace is not None and trace.get("actual_outcome") is not None),
    )

    steps: list[dict[str, str]] = []
    current_assigned = False
    for label, is_done in zip(CHECKLIST_LABELS, done_flags):
        if is_done:
            status = "done"
        elif not current_assigned:
            status = "current"
            current_assigned = True
        else:
            status = "pending"
        steps.append({"label": label, "status": status})

    return {
        "case_id": target_case_id,
        "completed_count": sum(1 for flag in done_flags if flag),
        "total_count": len(CHECKLIST_LABELS),
        "steps": steps,
    }


def _build_error_attribution_donut(
    resolved: list[dict[str, Any]],
    domain: str = "loans",
) -> dict[str, Any]:
    pack = get_domain_pack(domain)
    counts: Counter[str] = Counter()
    for trace in resolved:
        attr = trace.get("error_attribution")
        if not (isinstance(attr, dict) and attr.get("category")):
            predicted = trace.get("predicted_outcome")
            actual = trace.get("actual_outcome")
            if predicted is not None and actual is not None and predicted != actual:
                attr = pack.attribute_error(trace, str(actual))
        if isinstance(attr, dict) and attr.get("category"):
            counts[str(attr["category"])] += 1

    total_errors = sum(counts.values())
    if total_errors == 0:
        return {"total_errors": 0, "top_categories": []}

    top = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:3]
    top_categories = [
        {
            "category": cat,
            "label": value_label(cat),
            "count": count,
            "share": round(count / total_errors, 4),
        }
        for cat, count in top
    ]
    return {
        "total_errors": total_errors,
        "top_categories": top_categories,
    }


def _build_evidence_sources(
    repo: NirnayRepository,
    domain: str = "loans",
) -> list[dict[str, Any]]:
    sources = repo.get_sources(domain=domain)
    return [
        {
            "source_name": src["source_name"],
            "label": value_label(src["source_name"]),
            "reliability": float(src["reliability"]),
            "alpha": float(src["alpha"]),
            "beta": float(src["beta"]),
        }
        for src in sources.values()
    ]


def _build_recent_decisions(
    all_traces: list[dict[str, Any]],
    case_map: dict[str, dict[str, Any]],
    search_query: str,
) -> list[dict[str, Any]]:
    query = search_query.strip().lower()
    rows: list[dict[str, Any]] = []
    for trace in _most_recent_first(all_traces):
        case_id = str(trace.get("case_id") or "")
        case_info = case_map.get(case_id) or {}
        applicant_name = str(case_info.get("applicant_name") or case_id)
        job_id = trace.get("job_id") or case_info.get("job_id")
        if (
            query
            and query not in case_id.lower()
            and query not in applicant_name.lower()
            and query not in str(job_id or "").lower()
        ):
            continue
        decision = str(trace.get("decision") or "")
        timestamp = str(trace.get("timestamp") or "")
        rows.append(
            {
                "trace_id": str(trace.get("trace_id") or ""),
                "case_id": case_id,
                "applicant_name": applicant_name,
                "job_id": job_id,
                "overall_match": trace.get("overall_match"),
                "decision": decision,
                "decision_label": value_label(decision),
                "confidence": round(_trace_confidence(trace), 4),
                "timestamp": timestamp,
                "relative_time": relative_time(timestamp),
            }
        )
        if len(rows) >= 6:
            break
    return rows


def load_dashboard_metrics(
    repo: NirnayRepository,
    window: str = "All",
    search_query: str = "",
    selected_case_id: str | None = None,
    domain: str = "loans",
) -> dict[str, Any]:
    """Aggregate read-only dashboard KPIs, charts, checklist, and recent decisions."""
    resolved = repo.list_resolved_decisions(domain=domain)
    pending = repo.list_pending_decisions(domain=domain)
    all_traces = resolved + pending
    cases = repo.list_cases(domain=domain)
    case_map = {str(c["case_id"]): c for c in cases}

    human_reviews = repo.get_human_reviews()
    overridden_trace_ids = {
        str(r["trace_id"])
        for r in human_reviews
        if r.get("action") == "overridden" or r.get("status") == "overridden"
    }

    return {
        "kpis": _build_kpis(
            all_traces,
            resolved,
            domain=domain,
            overridden_trace_ids=overridden_trace_ids,
        ),
        "confidence_vs_reality": _build_confidence_vs_reality(resolved, window),
        "audit_checklist": _build_audit_checklist(repo, case_map, selected_case_id, domain=domain),
        "error_attribution_donut": _build_error_attribution_donut(resolved, domain=domain),
        "evidence_sources": _build_evidence_sources(repo, domain=domain),
        "recent_decisions": _build_recent_decisions(all_traces, case_map, search_query),
    }
