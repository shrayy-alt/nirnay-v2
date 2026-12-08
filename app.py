"""Nirnay — Auditable Credit Underwriting & Outcome Learning Streamlit UI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import networkx as nx
import plotly.graph_objects as go
import streamlit as st

from scripts.seed_db import seed_database
from src.config import load_settings
from src.db.repository import NirnayRepository
from src.engine.learning import compute_brier_score
from src.engine.pipeline import NirnayPipeline
from ui.format import brier_percent, format_datetime, percent, points, relative_time
from ui.labels import TOOLTIPS, clean_display_text, column_label, value_label

ACCENT_BLUE = "#2563EB"

DEMO_CASE_LABELS: dict[str, str] = {
    "CASE-A": "Case A — Clean Approve (Rohan Kulkarni · ₹12,00,000)",
    "CASE-B": "Case B — Conflicting Evidence (Priya Nair · ₹14,00,000)",
    "CASE-C": "Case C — Missing Information (Vikram Deshmukh · ₹8,00,000)",
    "CASE-D": "Case D — Hard Policy Block (Siddharth Verma · ₹18,00,000)",
    "CASE-E": "Case E — Confident but Wrong (Ananya Sharma · ₹10,00,000)",
}

REQUIRED_EVIDENCE_META: list[tuple[str, str, str]] = [
    ("stated_income", "application_form", "Stated Income (Application Form)"),
    ("credit_score", "credit_bureau", "Credit Score (CIBIL / Bureau)"),
    ("bank_inflows", "bank_statements", "Bank Inflows (Account Aggregator)"),
    ("employment_status", "employment_registry", "Employment Status (EPFO)"),
    ("fraud_check", "fraud_watchlist", "Fraud Watchlist Check"),
    ("income_proof", "income_proof", "Income Proof (ITR / Form-16)"),
]


def format_inr(amount: float | int | None) -> str:
    """Format a numeric amount in Indian Rupees with Indian digit grouping."""
    if amount is None:
        return "₹0"
    neg = amount < 0
    val = int(round(abs(float(amount))))
    s = str(val)
    if len(s) <= 3:
        grouped = s
    else:
        last3 = s[-3:]
        rest = s[:-3]
        parts: list[str] = []
        while len(rest) > 2:
            parts.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.append(rest)
        grouped = ",".join(reversed(parts)) + "," + last3
    return f"{'-' if neg else ''}₹{grouped}"


def render_decision_badge(decision: str) -> str:
    """Return styled HTML badge for Approve / Reject / Escalate to Human."""
    styles = {
        "APPROVE": ("#DCFCE7", "#166534", "#16A34A"),
        "REJECT": ("#FEE2E2", "#991B1B", "#DC2626"),
        "ESCALATE_TO_HUMAN": ("#FEF3C7", "#92400E", "#D97706"),
    }
    bg, fg, border = styles.get(decision, ("#E5E7EB", "#1F2937", "#6B7280"))
    label = value_label(decision)
    return (
        f'<span style="display:inline-block;padding:0.3rem 0.85rem;border-radius:999px;'
        f'background:{bg};color:{fg};border:1px solid {border};font-weight:700;'
        f'font-size:0.95rem;letter-spacing:0.02em;">{label}</span>'
    )


def ensure_seeded_database(db_path: str) -> NirnayRepository:
    """Ensure SQLite schema exists and seed demo/historical data if empty."""
    if db_path == ":memory:" or not Path(db_path).exists():
        seed_database(db_path, reset=False)
        return NirnayRepository(db_path)

    repo = NirnayRepository(db_path)
    repo.init_schema()
    if not repo.list_cases():
        seed_database(db_path, reset=False)
    return repo


def _list_all_traces(repo: NirnayRepository) -> list[dict[str, Any]]:
    """Return pending traces followed by resolved traces."""
    return [*repo.list_pending_decisions(), *repo.list_resolved_decisions()]


def _build_evidence_graph_figure(evidence_graph: dict[str, Any]) -> go.Figure:
    """Render a NetworkX evidence graph as an interactive Plotly figure."""
    nodes = evidence_graph.get("nodes") or []
    edges = evidence_graph.get("edges") or []

    graph = nx.DiGraph()
    for node in nodes:
        nid = str(node.get("id") or "")
        if nid:
            graph.add_node(
                nid,
                node_type=str(node.get("node_type") or node.get("type") or "evidence"),
                label=str(node.get("label") or nid),
            )
    for edge in edges:
        src = str(edge.get("source") or "")
        tgt = str(edge.get("target") or "")
        if src and tgt:
            graph.add_edge(src, tgt, relation=str(edge.get("relation") or "related"))

    if len(graph.nodes) == 0:
        fig = go.Figure()
        fig.update_layout(
            title="Evidence Graph (No graph nodes recorded for this trace)",
            height=320,
            margin=dict(l=20, r=20, t=55, b=20),
        )
        return fig

    pos = nx.spring_layout(graph, seed=42, k=0.9)

    relation_colors = {
        "supports": "#16A34A",
        "contradicts": "#DC2626",
        "requires": ACCENT_BLUE,
        "supported_by": "#64748B",
        "other": "#64748B",
    }

    edges_by_rel: dict[str, list[tuple[str, str]]] = {}
    for u, v, data in graph.edges(data=True):
        rel_name = str(data.get("relation") or "other")
        group = rel_name if rel_name in relation_colors else "other"
        edges_by_rel.setdefault(group, []).append((u, v))

    fig = go.Figure()
    for rel, color in relation_colors.items():
        edge_x: list[float | None] = []
        edge_y: list[float | None] = []
        for u, v in edges_by_rel.get(rel, []):
            x0, y0 = pos[u]
            x1, y1 = pos[v]
            edge_x.extend([x0, x1, None])
            edge_y.extend([y0, y1, None])
        if edge_x:
            fig.add_trace(
                go.Scatter(
                    x=edge_x,
                    y=edge_y,
                    mode="lines",
                    line=dict(width=1.8, color=color),
                    name=f"Edge: {value_label(rel)}",
                    hoverinfo="none",
                )
            )

    node_colors = {
        "evidence": ACCENT_BLUE,
        "claim": "#0EA5E9",
        "policy": "#7C3AED",
        "decision": "#16A34A",
        "applicant": "#334155",
        "other": "#64748B",
    }
    nodes_by_type: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for nid, data in graph.nodes(data=True):
        raw_type = str(data.get("node_type") or "other")
        group = raw_type if raw_type in node_colors else "other"
        nodes_by_type.setdefault(group, []).append((nid, data))

    for ntype, color in node_colors.items():
        xs: list[float] = []
        ys: list[float] = []
        texts: list[str] = []
        hovers: list[str] = []
        for nid, data in nodes_by_type.get(ntype, []):
            x, y = pos[nid]
            xs.append(x)
            ys.append(y)
            raw_ntype = str(data.get("node_type") or ntype)
            label = str(data.get("label") or nid)
            if raw_ntype == "decision":
                raw_dec = label.split(":", 1)[1].strip() if ":" in label else label
                label = value_label(raw_dec)
            elif raw_ntype == "evidence":
                if ":" in label:
                    src_part, rest = label.split(":", 1)
                    label = f"{value_label(src_part.strip())}: {clean_display_text(rest.strip())}"
                else:
                    label = clean_display_text(label)
            short = label if len(label) <= 28 else f"{label[:25]}..."
            texts.append(short)
            hovers.append(f"<b>{nid}</b> ({value_label(raw_ntype)})<br>{label}")
        if xs:
            fig.add_trace(
                go.Scatter(
                    x=xs,
                    y=ys,
                    mode="markers+text",
                    marker=dict(size=18, color=color, line=dict(width=1.5, color="#FFFFFF")),
                    text=texts,
                    textposition="top center",
                    hovertext=hovers,
                    hoverinfo="text",
                    name=f"Node: {value_label(ntype)}",
                )
            )

    fig.update_layout(
        title="Interactive Evidence & Policy Graph",
        showlegend=True,
        hovermode="closest",
        height=460,
        margin=dict(l=20, r=20, t=55, b=20),
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        plot_bgcolor="#F8FAFC",
    )
    return fig


def _render_sidebar(pipeline: NirnayPipeline, repo: NirnayRepository) -> None:
    """Render LLM provider health, outcome simulation, and recent decisions in sidebar."""
    with st.sidebar:
        st.markdown(
            f"<h2 style='color:{ACCENT_BLUE};margin-bottom:0.2rem;'>⚖️ Nirnay</h2>"
            "<p style='color:#64748B;font-size:0.85rem;margin-top:0;'>"
            "Auditable Credit Underwriting</p>",
            unsafe_allow_html=True,
        )
        st.divider()

        health_list = pipeline.router.get_health()
        active_provider = next(
            (h["provider"] for h in health_list if h.get("configured")),
            "mock",
        )
        st.markdown("**Active LLM Provider**")
        st.markdown(
            f"<span style='display:inline-block;padding:0.25rem 0.65rem;border-radius:6px;"
            f"background:{ACCENT_BLUE};color:#FFFFFF;font-weight:600;font-size:0.85rem;'>"
            f"{value_label(active_provider)}</span>",
            unsafe_allow_html=True,
        )

        st.markdown("**Provider Health**")
        for h in health_list:
            pname = str(h.get("provider", ""))
            label = value_label(pname)
            ready = bool(h.get("configured"))
            icon = "🟢" if ready else "⚪"
            status_txt = value_label(str(h.get("status") or ("ready" if ready else "unconfigured")))
            st.caption(f"{icon} **{label}** — {status_txt}")

        st.divider()
        st.markdown("**Outcome Simulation**")
        if st.button("Simulate Outcomes", type="primary", use_container_width=True):
            results = pipeline.simulate_pending_outcomes()
            st.session_state["last_simulation_results"] = results
            if results:
                st.session_state["last_learning_result"] = results[-1]
                st.session_state["learning_trace_id"] = results[-1]["trace"]["trace_id"]
                st.session_state["outcome_trace_select"] = results[-1]["trace"]["trace_id"]
                st.success(f"Resolved {len(results)} pending trace(s).")
            else:
                st.info("No pending traces to simulate.")

        st.divider()
        st.markdown("**Recent Decisions**")
        recent = _list_all_traces(repo)[:5]
        if recent:
            for item in recent:
                dec_label = value_label(str(item.get("decision") or ""))
                rel_ts = relative_time(item.get("timestamp"))
                st.caption(f"**{item['case_id']}** · {dec_label} · {rel_ts}")
        else:
            st.caption("No decisions recorded yet.")


def _render_decide_tab(repo: NirnayRepository, pipeline: NirnayPipeline) -> None:
    """Render Tab 1: Demo/Custom decision runner and confidence summary."""
    st.subheader("Run Underwriting Decision")

    mode = st.radio(
        "Input Mode",
        options=["Demo Case (A–E)", "Custom Applicant"],
        horizontal=True,
    )

    if mode == "Demo Case (A–E)":
        case_ids = list(DEMO_CASE_LABELS.keys())
        selected_case_id = st.selectbox(
            "Select Demo Case",
            options=case_ids,
            format_func=lambda cid: DEMO_CASE_LABELS[cid],
        )
        case = repo.get_case(selected_case_id)
        if case:
            st.caption(
                f"Applicant: **{case['applicant_name']}** · "
                f"Requested: **{format_inr(case['requested_amount'])}** · "
                f"Purpose: {case['purpose']}"
            )
        if st.button("Run Decision", type="primary"):
            trace = pipeline.run_decision(selected_case_id)
            st.session_state["active_trace_id"] = trace["trace_id"]
            st.session_state["audit_trace_select"] = trace["trace_id"]
    else:
        with st.form("custom_applicant_form"):
            col1, col2, col3 = st.columns(3)
            with col1:
                applicant_name = st.text_input("Applicant Name", value="Kiran Deshmukh")
                stated_income = st.number_input(
                    "Stated Annual Income (₹)", min_value=0, value=1200000, step=50000
                )
                loan_amount = st.number_input(
                    "Loan Amount (₹)", min_value=10000, value=500000, step=25000
                )
            with col2:
                credit_score = st.number_input(
                    "Credit Score (CIBIL)", min_value=300, max_value=900, value=750, step=5
                )
                bank_income = st.number_input(
                    "Bank-Verified Annual Income (₹)", min_value=0, value=1180000, step=50000
                )
                employment_months = st.number_input(
                    "Employment Tenure (Months)", min_value=0, max_value=480, value=36, step=3
                )
            with col3:
                kyc_verified = st.checkbox("KYC Verified", value=True)
                fraud_hit = st.checkbox("Fraud Watchlist Hit", value=False)
                st.markdown("**Included Evidence Sources**")
                inc_flags: dict[str, bool] = {}
                for ev_type, _, label in REQUIRED_EVIDENCE_META:
                    inc_flags[ev_type] = st.checkbox(label, value=True, key=f"inc_{ev_type}")

            submitted = st.form_submit_button("Run Custom Decision", type="primary")
            if submitted:
                evidence_items: list[dict[str, Any]] = []
                dti_est = round(min(0.95, float(loan_amount) / max(float(stated_income), 1.0) * 0.35), 2)
                if inc_flags["stated_income"]:
                    evidence_items.append(
                        {
                            "source_name": "application_form",
                            "evidence_type": "stated_income",
                            "content": {
                                "annual_income": float(stated_income),
                                "currency": "INR",
                                "kyc_verified": bool(kyc_verified),
                            },
                        }
                    )
                if inc_flags["credit_score"]:
                    evidence_items.append(
                        {
                            "source_name": "credit_bureau",
                            "evidence_type": "credit_score",
                            "content": {
                                "score": int(credit_score),
                                "bureau": "CIBIL",
                                "dti": dti_est,
                            },
                        }
                    )
                if inc_flags["bank_inflows"]:
                    evidence_items.append(
                        {
                            "source_name": "bank_statements",
                            "evidence_type": "bank_inflows",
                            "content": {
                                "annual_inflow": float(bank_income),
                                "monthly_avg": round(float(bank_income) / 12.0),
                                "currency": "INR",
                            },
                        }
                    )
                if inc_flags["employment_status"]:
                    evidence_items.append(
                        {
                            "source_name": "employment_registry",
                            "evidence_type": "employment_status",
                            "content": {
                                "status": "verified_salaried" if employment_months >= 6 else "unverified",
                                "tenure_months": int(employment_months),
                            },
                        }
                    )
                if inc_flags["fraud_check"]:
                    evidence_items.append(
                        {
                            "source_name": "fraud_watchlist",
                            "evidence_type": "fraud_check",
                            "content": {
                                "flagged": bool(fraud_hit),
                                "watchlist_hits": 1 if fraud_hit else 0,
                            },
                        }
                    )
                if inc_flags["income_proof"]:
                    evidence_items.append(
                        {
                            "source_name": "income_proof",
                            "evidence_type": "income_proof",
                            "content": {
                                "itr_verified_income": float(bank_income),
                                "assessment_year": "2025-26",
                                "currency": "INR",
                            },
                        }
                    )

                case_id = repo.create_custom_case(
                    {
                        "applicant_name": applicant_name.strip() or "Custom Applicant",
                        "requested_amount": float(loan_amount),
                        "currency": "INR",
                        "purpose": "Personal Loan",
                        "is_demo": 0,
                    },
                    evidence_items,
                )
                trace = pipeline.run_decision(case_id)
                st.session_state["active_trace_id"] = trace["trace_id"]
                st.session_state["audit_trace_select"] = trace["trace_id"]

    active_trace_id = st.session_state.get("active_trace_id")
    trace = repo.get_decision_trace(active_trace_id) if active_trace_id else None
    if trace is None:
        all_traces = _list_all_traces(repo)
        trace = all_traces[0] if all_traces else None

    if trace:
        st.divider()
        case = repo.get_case(trace["case_id"])
        uncertainty = trace.get("uncertainty") or {}
        final_conf = float(uncertainty.get("final_confidence", 0.0))
        llm_conf = float(uncertainty.get("llm_stated", 0.0))
        gap = llm_conf - final_conf

        col_a, col_b, col_c, col_d = st.columns(4)
        with col_a:
            st.markdown("**Decision**")
            st.markdown(render_decision_badge(str(trace["decision"])), unsafe_allow_html=True)
        with col_b:
            st.metric("Final Confidence", percent(final_conf))
        with col_c:
            st.metric("LLM-Stated Confidence", percent(llm_conf), delta=f"Gap: {points(gap)}", delta_color="off")
        with col_d:
            st.metric("Predicted Outcome", value_label(trace.get("predicted_outcome")))

        st.progress(
            min(1.0, max(0.0, final_conf)),
            text=f"Calibrated Confidence: {percent(final_conf)} (vs LLM-stated {percent(llm_conf)})",
        )

        amount_str = format_inr(case["requested_amount"]) if case else "—"
        name_str = case["applicant_name"] if case else trace["case_id"]
        decided_str = format_datetime(trace.get("timestamp"))
        st.markdown(
            f"**Trace:** `{trace['trace_id']}` · **Case:** `{trace['case_id']}` ({name_str}, {amount_str}) · "
            f"**Provider:** {value_label(trace.get('provider_used'))} · **Decided:** {decided_str}"
        )
        st.caption(
            f"Conflicts: {len(trace.get('conflicts') or [])} · "
            f"Missing Info: {len(trace.get('missing_info') or [])} · "
            f"Policy Checks: {len(trace.get('policy_checks') or [])}"
        )
        for step in trace.get("reasoning_path") or []:
            desc = clean_display_text(step.get("description") or step.get("claim") or "")
            st.markdown(f"- **Step {step.get('step', '?')}:** {desc}")


def _render_audit_tab(repo: NirnayRepository) -> None:
    """Render Tab 2: Provenance table, interactive graph, conflicts, policy, formula, JSON."""
    st.subheader("Decision Audit Trail")
    traces = _list_all_traces(repo)
    if not traces:
        st.info("No decision traces available yet. Run a decision in the Decide tab.")
        return

    trace_ids = [str(t["trace_id"]) for t in traces]
    default_id = st.session_state.get("active_trace_id")
    fallback_id = default_id if default_id in trace_ids else trace_ids[0]
    if st.session_state.get("audit_trace_select") not in trace_ids:
        st.session_state["audit_trace_select"] = fallback_id
    st.session_state.setdefault("audit_trace_select", fallback_id)

    selected_id = st.selectbox(
        "Select Trace to Inspect",
        options=trace_ids,
        key="audit_trace_select",
    )
    trace = repo.get_decision_trace(selected_id)
    if not trace:
        st.warning("Selected trace not found.")
        return

    # 1. Provenance-tagged evidence table
    st.markdown("#### Evidence Provenance")
    evidence = trace.get("evidence") or []
    if evidence:
        rows = []
        for ev in evidence:
            content_hash = str(ev.get("content_hash") or "")
            rows.append(
                {
                    "evidence_id": str(ev.get("evidence_id") or ev.get("id") or "—"),
                    "source": value_label(ev.get("source") or ev.get("source_name")),
                    "source_type": value_label(ev.get("source_type") or ev.get("evidence_type")),
                    "retrieved_at": format_datetime(ev.get("retrieved_at") or ev.get("timestamp")),
                    "content_hash[:12]": content_hash[:12] if content_hash else "—",
                    "source_reliability": round(float(ev.get("source_reliability", 0.0)) * 100),
                }
            )
        st.dataframe(
            rows,
            use_container_width=True,
            hide_index=True,
            column_config={
                "evidence_id": st.column_config.TextColumn(
                    column_label("evidence_id"),
                    help="Unique evidence reference code",
                ),
                "source": st.column_config.TextColumn(column_label("source")),
                "source_type": st.column_config.TextColumn(column_label("source_type")),
                "retrieved_at": st.column_config.TextColumn(column_label("retrieved_at")),
                "content_hash[:12]": st.column_config.TextColumn(
                    column_label("content_hash[:12]"),
                    help=TOOLTIPS["content_hash[:12]"],
                ),
                "source_reliability": st.column_config.NumberColumn(
                    column_label("source_reliability"),
                    format="%.0f%%",
                ),
            },
        )
    else:
        st.info("No inline evidence records stored on this trace.")

    # 2. Interactive Plotly NetworkX Evidence Graph
    st.markdown("#### Evidence & Policy Graph")
    fig = _build_evidence_graph_figure(trace.get("evidence_graph") or {})
    st.plotly_chart(fig, use_container_width=True)

    # 3. Conflicts & Missing Info
    col_left, col_right = st.columns(2)
    with col_left:
        st.markdown("#### Detected Conflicts")
        conflicts = trace.get("conflicts") or []
        if conflicts:
            for c in conflicts:
                sev = value_label(str(c.get("severity") or "medium"))
                desc = clean_display_text(c.get("description") or c.get("reason") or str(c))
                st.warning(f"**[{sev}]** {desc}")
        else:
            st.success("No conflicts detected.")

    with col_right:
        st.markdown("#### Missing Information Checklist")
        missing = set(str(m) for m in (trace.get("missing_info") or []))
        for ev_type, _, label in REQUIRED_EVIDENCE_META:
            if ev_type in missing:
                st.markdown(f"- ❌ **{label}** — *Missing*")
            else:
                st.markdown(f"- ✅ {label}")

    # 4. Policy Checks
    st.markdown("#### Policy Checks")
    policy_checks = trace.get("policy_checks") or []
    if policy_checks:
        policy_rows = [
            {
                "policy_id": str(p.get("policy_id") or "—"),
                "name": value_label(p.get("name")),
                "rule_type": value_label(p.get("rule_type")),
                "passed": "Passed" if p.get("passed") else "Failed",
                "action_taken": value_label(p.get("action_taken")) if p.get("action_taken") else "None",
                "details": clean_display_text(str(p.get("details") or "—")),
            }
            for p in policy_checks
        ]
        st.dataframe(
            policy_rows,
            use_container_width=True,
            hide_index=True,
            column_config={
                "policy_id": st.column_config.TextColumn(column_label("policy_id")),
                "name": st.column_config.TextColumn(column_label("name")),
                "rule_type": st.column_config.TextColumn(column_label("rule_type")),
                "passed": st.column_config.TextColumn(column_label("passed")),
                "action_taken": st.column_config.TextColumn(column_label("action_taken")),
                "details": st.column_config.TextColumn(column_label("details")),
            },
        )
    else:
        st.info("No policy checks recorded for this trace.")

    # 5. Confidence Breakdown Formula
    st.markdown("#### Confidence Breakdown")
    u = trace.get("uncertainty") or {}
    ev_score = float(u.get("evidence_score", 0.0))
    c_pen = float(u.get("conflict_penalty", 0.0))
    m_pen = float(u.get("missing_penalty", 0.0))
    cal = float(u.get("calibration_factor", 1.0))
    final_c = float(u.get("final_confidence", 0.0))
    llm_s = float(u.get("llm_stated", 0.0))

    cb1, cb2, cb3, cb4, cb5 = st.columns(5)
    cb1.metric("Evidence Support", percent(ev_score))
    cb2.metric("Conflict Penalty", percent(c_pen))
    cb3.metric("Missing Info Penalty", percent(m_pen))
    cb4.metric("Calibration Factor", percent(cal))
    cb5.metric("Final Confidence", percent(final_c))

    st.code(
        f"final_confidence = clamp(evidence_score * (1 - conflict_penalty) * (1 - missing_penalty) * calibration_factor, 0, 1)\n"
        f"                 = clamp({ev_score:.4f} * (1 - {c_pen:.4f}) * (1 - {m_pen:.4f}) * {cal:.4f}, 0, 1)\n"
        f"                 = {final_c:.4f}   (LLM stated: {llm_s:.4f})",
        language="text",
    )

    # 6. Raw JSON Trace + Download
    st.download_button(
        label="Download Trace JSON",
        data=json.dumps(trace, indent=2),
        file_name=f"{trace['trace_id']}.json",
        mime="application/json",
    )
    with st.expander("Raw JSON Trace"):
        st.caption(f"Decision: {value_label(trace.get('decision'))}, Confidence: {percent(final_c)}")
        st.json(trace)


def _render_outcome_tab(repo: NirnayRepository, pipeline: NirnayPipeline) -> None:
    """Render Tab 3: Outcome resolution, error attribution, and Beta/Brier deltas."""
    st.subheader("Outcome Resolution & Learning")
    traces = _list_all_traces(repo)
    if not traces:
        st.info("No traces found.")
        return

    trace_ids = [str(t["trace_id"]) for t in traces]
    preferred = st.session_state.get("learning_trace_id") or "TRACE-CASE-E-SEED"
    fallback_id = preferred if preferred in trace_ids else trace_ids[0]
    if st.session_state.get("outcome_trace_select") not in trace_ids:
        st.session_state["outcome_trace_select"] = fallback_id
    st.session_state.setdefault("outcome_trace_select", fallback_id)

    selected_id = st.selectbox(
        "Select Trace",
        options=trace_ids,
        key="outcome_trace_select",
    )
    trace = repo.get_decision_trace(selected_id)
    if not trace:
        return

    actual = trace.get("actual_outcome")
    predicted = trace.get("predicted_outcome")

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Case / Decision", f"{trace['case_id']} · {value_label(trace['decision'])}")
    with col2:
        st.metric("Predicted Outcome", value_label(predicted))
    with col3:
        st.metric("Actual Outcome", value_label(actual) if actual else "Pending")

    if actual is None:
        st.info(
            "This trace is pending outcome resolution. Record an actual outcome below "
            "or click **Simulate Outcomes** in the sidebar."
        )
        chosen_outcome = st.radio(
            "Actual Outcome",
            options=["defaulted", "repaid"],
            format_func=value_label,
            horizontal=True,
        )
        if st.button("Record Actual Outcome", type="primary"):
            result = pipeline.record_outcome(selected_id, chosen_outcome)
            st.session_state["last_learning_result"] = result
            st.session_state["learning_trace_id"] = selected_id
            st.rerun()
    else:
        matched = predicted == actual
        if matched:
            st.success(f"Prediction matched actual outcome ({value_label(actual)}).")
        else:
            st.error(
                f"Prediction mismatch: predicted {value_label(predicted)}, actual {value_label(actual)}."
            )

        attr = trace.get("error_attribution")
        if attr:
            st.markdown("#### Error Attribution")
            raw_cat = attr.get("category") or ", ".join(attr.get("blamed_sources") or ["unforeseeable"])
            category = value_label(raw_cat)
            explanation = clean_display_text(attr.get("explanation") or attr.get("reason") or str(attr))
            st.warning(f"**Category:** {category} — {explanation}")

    learning_res = st.session_state.get("last_learning_result")
    if learning_res and learning_res["trace"]["trace_id"] == selected_id:
        st.markdown("#### Before / After Learning Delta")
        b_before = float(learning_res["before_brier"])
        b_after = float(learning_res["after_brier"])
        c1, c2 = st.columns(2)
        with c1:
            st.metric(
                "Calibration Error (Before)",
                brier_percent(b_before),
                help=TOOLTIPS["calibration_error"],
            )
        with c2:
            st.metric(
                "Calibration Error (After)",
                brier_percent(b_after),
                delta=points(b_after - b_before),
                delta_color="inverse",
                help=TOOLTIPS["calibration_error"],
            )

        updates = learning_res.get("source_updates") or []
        if updates:
            st.dataframe(
                [
                    {
                        "source_name": value_label(u["source_name"]),
                        "aligned": "Yes" if u["aligned"] else "No",
                        "before_reliability": round(float(u["before_reliability"]) * 100),
                        "after_reliability": round(float(u["after_reliability"]) * 100),
                        "delta": points(float(u["after_reliability"]) - float(u["before_reliability"])),
                        "alpha": u["alpha"],
                        "beta": u["beta"],
                    }
                    for u in updates
                ],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "source_name": st.column_config.TextColumn(column_label("source_name")),
                    "aligned": st.column_config.TextColumn(column_label("aligned")),
                    "before_reliability": st.column_config.NumberColumn(
                        column_label("before_reliability"), format="%.0f%%"
                    ),
                    "after_reliability": st.column_config.NumberColumn(
                        column_label("after_reliability"), format="%.0f%%"
                    ),
                    "delta": st.column_config.TextColumn("Change"),
                    "alpha": st.column_config.NumberColumn(column_label("alpha"), format="%.0f"),
                    "beta": st.column_config.NumberColumn(column_label("beta"), format="%.0f"),
                },
            )
    else:
        st.markdown("#### Current Source Reliability Priors")
        sources = list(repo.get_sources().values())
        st.dataframe(
            [
                {
                    "source_name": value_label(s["source_name"]),
                    "alpha": s["alpha"],
                    "beta": s["beta"],
                    "reliability": round(float(s["reliability"]) * 100),
                }
                for s in sources
            ],
            use_container_width=True,
            hide_index=True,
            column_config={
                "source_name": st.column_config.TextColumn(column_label("source_name")),
                "alpha": st.column_config.NumberColumn(column_label("alpha"), format="%.0f"),
                "beta": st.column_config.NumberColumn(column_label("beta"), format="%.0f"),
                "reliability": st.column_config.NumberColumn(
                    column_label("reliability"), format="%.0f%%"
                ),
            },
        )


def _render_dashboard_tab(repo: NirnayRepository) -> None:
    """Render Tab 4: Accuracy, calibration curve, Brier score, and reliability history."""
    st.subheader("Calibration & Learning Dashboard")

    resolved = repo.list_resolved_decisions()
    bins = repo.get_calibration_bins()
    history = repo.get_reliability_history()

    total_resolved = len(resolved)
    correct = sum(1 for t in resolved if t.get("predicted_outcome") == t.get("actual_outcome"))
    accuracy = (correct / total_resolved) if total_resolved > 0 else 0.0
    brier = compute_brier_score(resolved)

    k1, k2, k3 = st.columns(3)
    with k1:
        st.metric("Resolved Decisions", f"{total_resolved}")
    with k2:
        st.metric("Overall Accuracy", percent(accuracy))
    with k3:
        st.metric(
            "Calibration Error",
            brier_percent(brier),
            help=TOOLTIPS["calibration_error"],
        )

    col_left, col_right = st.columns(2)

    with col_left:
        non_empty = [b for b in bins if int(b.get("sample_count", 0)) > 0]
        cal_fig = go.Figure()
        cal_fig.add_trace(
            go.Scatter(
                x=[0.0, 1.0],
                y=[0.0, 1.0],
                mode="lines",
                name="Perfect Calibration",
                line=dict(dash="dash", color="#94A3B8"),
            )
        )
        if non_empty:
            cal_fig.add_trace(
                go.Scatter(
                    x=[float(b["avg_confidence"]) for b in non_empty],
                    y=[float(b["empirical_accuracy"]) for b in non_empty],
                    mode="lines+markers",
                    name="Actual Accuracy",
                    line=dict(color=ACCENT_BLUE, width=2.5),
                    marker=dict(size=9),
                    text=[f"{b['bin_label']} ({b['sample_count']} cases)" for b in non_empty],
                )
            )
        cal_fig.update_layout(
            title="Calibration Curve (Predicted vs Actual)",
            xaxis_title="Predicted Confidence",
            yaxis_title="Actual Accuracy",
            xaxis=dict(range=[0, 1], tickformat=".0%"),
            yaxis=dict(range=[0, 1], tickformat=".0%"),
            height=380,
            margin=dict(l=20, r=20, t=55, b=20),
        )
        st.plotly_chart(cal_fig, use_container_width=True)

    with col_right:
        rel_fig = go.Figure()
        by_source: dict[str, list[dict[str, Any]]] = {}
        for row in history:
            by_source.setdefault(str(row["source_name"]), []).append(row)
        for src_name, items in sorted(by_source.items()):
            ordered_items = sorted(items, key=lambda r: str(r.get("recorded_at") or ""))
            rel_fig.add_trace(
                go.Scatter(
                    x=[str(i["recorded_at"]) for i in ordered_items],
                    y=[float(i["reliability"]) for i in ordered_items],
                    text=[format_datetime(str(i["recorded_at"])) for i in ordered_items],
                    hovertemplate="%{text}<br>Reliability: %{y:.0%}<extra>%{fullData.name}</extra>",
                    mode="lines+markers",
                    name=value_label(src_name),
                )
            )
        rel_fig.update_layout(
            title="Source Reliability Over Time",
            xaxis_title="Recorded On",
            yaxis_title="Reliability",
            xaxis=dict(tickformat="%d %b %Y"),
            yaxis=dict(range=[0, 1.05], tickformat=".0%"),
            height=380,
            margin=dict(l=20, r=20, t=55, b=20),
        )
        st.plotly_chart(rel_fig, use_container_width=True)

    ordered = sorted(resolved, key=lambda t: str(t.get("timestamp") or ""))
    brier_fig = go.Figure()
    if ordered:
        sample_indices = list(range(10, len(ordered) + 1, 10))
        if len(ordered) not in sample_indices:
            sample_indices.append(len(ordered))
        brier_x = sample_indices
        brier_y = [compute_brier_score(ordered[:idx]) for idx in sample_indices]
        brier_fig.add_trace(
            go.Scatter(
                x=brier_x,
                y=brier_y,
                mode="lines+markers",
                name="Cumulative Calibration Error",
                line=dict(color=ACCENT_BLUE, width=2.5),
                marker=dict(size=7),
            )
        )
    brier_fig.update_layout(
        title="Calibration Error Trend (Cumulative)",
        xaxis_title="Resolved Decisions (Chronological)",
        yaxis_title="Calibration Error",
        yaxis=dict(tickformat=".0%"),
        height=340,
        margin=dict(l=20, r=20, t=55, b=20),
    )
    st.plotly_chart(brier_fig, use_container_width=True)

    st.markdown("#### Calibration Bins")
    if bins:
        bin_rows = [
            {
                "bin_label": f"{percent(b.get('bin_low'))}–{percent(b.get('bin_high'))}",
                "sample_count": int(b.get("sample_count", 0)),
                "avg_confidence": round(float(b.get("avg_confidence", 0.0)) * 100),
                "empirical_accuracy": round(float(b.get("empirical_accuracy", 0.0)) * 100),
                "calibration_factor": round(float(b.get("calibration_factor", 1.0)) * 100),
            }
            for b in bins
        ]
        st.dataframe(
            bin_rows,
            use_container_width=True,
            hide_index=True,
            column_config={
                "bin_label": st.column_config.TextColumn(column_label("bin_label")),
                "sample_count": st.column_config.NumberColumn(column_label("sample_count"), format="%.0f"),
                "avg_confidence": st.column_config.NumberColumn(
                    column_label("avg_confidence"), format="%.0f%%"
                ),
                "empirical_accuracy": st.column_config.NumberColumn(
                    column_label("empirical_accuracy"), format="%.0f%%"
                ),
                "calibration_factor": st.column_config.NumberColumn(
                    column_label("calibration_factor"), format="%.0f%%"
                ),
            },
        )


def main() -> None:
    """Entrypoint for the Nirnay Streamlit application."""
    st.set_page_config(
        page_title="Nirnay — Auditable Underwriting",
        page_icon="⚖️",
        layout="wide",
    )

    settings = load_settings()
    repo = ensure_seeded_database(settings.db_path)
    pipeline = NirnayPipeline(repo=repo, settings=settings)

    _render_sidebar(pipeline, repo)

    st.markdown(
        f"<h1 style='margin-bottom:0.2rem;'>Nirnay <span style='color:{ACCENT_BLUE};'>"
        "Auditable Underwriting</span></h1>",
        unsafe_allow_html=True,
    )
    st.caption("Evidence provenance · Conflict & policy gates · Calibrated confidence · Outcome learning")

    tab_decide, tab_audit, tab_outcome, tab_dashboard = st.tabs(
        ["Decide", "Audit Trail", "Outcome & Learning", "Dashboard"]
    )

    with tab_decide:
        _render_decide_tab(repo, pipeline)

    with tab_audit:
        _render_audit_tab(repo)

    with tab_outcome:
        _render_outcome_tab(repo, pipeline)

    with tab_dashboard:
        _render_dashboard_tab(repo)


if __name__ == "__main__":
    main()
