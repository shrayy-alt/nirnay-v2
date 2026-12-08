"""Nirnay — Auditable Decision Engine (Loan Approval & Recruitment Screening)."""

from __future__ import annotations

import html
import json
import os
from pathlib import Path
from typing import Any

import networkx as nx
import plotly.graph_objects as go
import streamlit as st

from scripts.seed_db import seed_database
from src.config import Settings, load_settings
from src.db.repository import NirnayRepository
from src.engine.pipeline import NirnayPipeline
from ui.components import (
    badge,
    checklist,
    confidence_ring,
    dark_card,
    donut,
    evidence_sources_card,
    kpi_card,
    list_row,
)
from ui.format import brier_percent, format_datetime, percent, points
from ui.labels import TOOLTIPS, clean_display_text, column_label, value_label
from ui.metrics import load_dashboard_metrics
from ui.recruitment_pages import (
    RECRUITMENT_NAV_PAGES,
    render_candidate_ranking,
    render_decision_review,
    render_new_screening,
    render_recruitment_audit_trail,
    render_recruitment_dashboard,
)
from ui.theme import TOKENS, get_greeting, inject_theme

NAV_PAGES: tuple[str, ...] = (
    "Dashboard",
    "New Decision",
    "Audit Trail",
    "Outcomes & Learning",
    "Settings",
)

DOMAIN_LABEL_TO_ID: dict[str, str] = {
    "Loan Approval": "loans",
    "Recruitment": "recruitment",
}
DOMAIN_ID_TO_LABEL: dict[str, str] = {v: k for k, v in DOMAIN_LABEL_TO_ID.items()}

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


def _list_all_traces(
    repo: NirnayRepository, domain: str = "loans"
) -> list[dict[str, Any]]:
    """Return pending traces followed by resolved traces for a domain."""
    return [
        *repo.list_pending_decisions(domain=domain),
        *repo.list_resolved_decisions(domain=domain),
    ]


def _decision_tone(decision: str) -> str:
    return {
        "APPROVE": "green",
        "REJECT": "red",
        "ESCALATE_TO_HUMAN": "amber",
    }.get(decision, "neutral")


def _user_initials(name: str) -> str:
    parts = [p for p in name.strip().split() if p]
    if not parts:
        return "A"
    if len(parts) == 1:
        return parts[0][0].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def _active_provider_info(health_list: list[dict[str, Any]]) -> tuple[str, str, str]:
    """Return (provider_label, dot_hex, status_text) for the active LLM provider."""
    by_name = {str(h.get("provider") or ""): h for h in health_list}
    if (by_name.get("anthropic") or {}).get("configured"):
        return ("Claude", TOKENS["success"], "Ready")
    if (by_name.get("gemini") or {}).get("configured"):
        return ("Gemini", TOKENS["warning"], "Ready")
    return ("Offline", TOKENS["muted"], "Mock Mode")


def _page_header(title: str, subtitle: str) -> None:
    st.markdown(
        f"<h1 style='font-size:1.65rem;font-weight:800;margin:0;color:{TOKENS['ink']};'>"
        f"{html.escape(title)}</h1>"
        f"<p style='margin:2px 0 14px 0;font-size:0.88rem;color:{TOKENS['muted']};'>"
        f"{html.escape(subtitle)}</p>",
        unsafe_allow_html=True,
    )


def _navigate_to(page: str) -> None:
    allowed = (*NAV_PAGES, *RECRUITMENT_NAV_PAGES)
    if page in allowed:
        st.session_state["pending_nav_page"] = page
        st.rerun()


def _build_confidence_vs_reality_figure(batches: list[dict[str, Any]]) -> go.Figure:
    """Build smooth FinFlow-styled spline chart comparing Predicted Confidence vs Actual Accuracy."""
    x_vals = [str(b["batch_label"]) for b in batches]
    pred_vals = [float(b["predicted_confidence"]) for b in batches]
    act_vals = [float(b["actual_accuracy"]) for b in batches]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x_vals,
            y=pred_vals,
            mode="lines+markers",
            name="Predicted Confidence",
            line=dict(color=TOKENS["ink"], width=3, shape="spline", smoothing=1.1),
            marker=dict(size=6, color=TOKENS["ink"]),
            hovertemplate="%{x}<br>Predicted Confidence: %{y:.0%}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x_vals,
            y=act_vals,
            mode="lines+markers",
            name="Actual Accuracy",
            line=dict(color=TOKENS["accent"], width=3, shape="spline", smoothing=1.1),
            marker=dict(size=6, color=TOKENS["accent"]),
            fill="tozeroy",
            fillcolor="rgba(245, 138, 7, 0.10)",
            hovertemplate="%{x}<br>Actual Accuracy: %{y:.0%}<extra></extra>",
        )
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=290,
        margin=dict(l=12, r=12, t=34, b=10),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
            font=dict(size=12, color=TOKENS["muted"]),
        ),
        xaxis=dict(
            showgrid=False,
            zeroline=False,
            tickfont=dict(size=11, color=TOKENS["muted"]),
        ),
        yaxis=dict(
            range=[0, 1.05],
            tickformat=".0%",
            gridcolor="rgba(17, 24, 39, 0.06)",
            zeroline=False,
            tickfont=dict(size=11, color=TOKENS["muted"]),
        ),
        hovermode="x unified",
    )
    return fig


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
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            height=300,
            margin=dict(l=20, r=20, t=48, b=20),
        )
        return fig

    pos = nx.spring_layout(graph, seed=42, k=0.9)

    relation_colors = {
        "supports": TOKENS["success"],
        "contradicts": TOKENS["danger"],
        "requires": TOKENS["accent"],
        "supported_by": "#9CA3AF",
        "other": "#9CA3AF",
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
        "evidence": TOKENS["accent"],
        "claim": "#0EA5E9",
        "policy": "#7C3AED",
        "decision": TOKENS["success"],
        "applicant": TOKENS["ink"],
        "other": TOKENS["muted"],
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
            hovers.append(f"<b>{html.escape(nid)}</b> ({value_label(raw_ntype)})<br>{html.escape(label)}")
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
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(249,250,251,0.7)",
        showlegend=True,
        hovermode="closest",
        height=420,
        margin=dict(l=16, r=16, t=24, b=16),
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
    )
    return fig


def _render_sidebar(
    pipeline: NirnayPipeline,
    user_name: str,
    default_domain: str = "loans",
) -> tuple[str, str]:
    """Render the 240px white FinFlow-styled sidebar and return (active_domain, active_page)."""
    default_label = DOMAIN_ID_TO_LABEL.get(default_domain, "Loan Approval")
    st.session_state.setdefault("active_domain_label", default_label)
    st.session_state.setdefault("nav_page", "Dashboard")

    with st.sidebar:
        st.markdown(
            f'<div style="display:flex;align-items:center;gap:10px;margin-bottom:16px;">'
            f'<div style="width:36px;height:36px;border-radius:11px;background:{TOKENS["accent"]};'
            f'display:flex;align-items:center;justify-content:center;color:#FFFFFF;'
            f'font-weight:800;font-size:1.05rem;box-shadow:0 4px 12px rgba(245,138,7,0.28);">N</div>'
            f"<div>"
            f'<div style="font-size:1.08rem;font-weight:800;color:{TOKENS["ink"]};line-height:1.1;">Nirnay</div>'
            f'<div style="font-size:0.72rem;color:{TOKENS["muted"]};font-weight:500;">Auditable Decision Engine</div>'
            f"</div></div>",
            unsafe_allow_html=True,
        )

        selected_domain_label = st.selectbox(
            "Domain",
            options=list(DOMAIN_LABEL_TO_ID.keys()),
            key="active_domain_label",
            label_visibility="collapsed",
        )
        active_domain = DOMAIN_LABEL_TO_ID.get(str(selected_domain_label), "loans")
        prev_domain = st.session_state.get("_prev_active_domain")
        if prev_domain is not None and prev_domain != active_domain:
            for key in (
                "active_trace_id",
                "audit_trace_select",
                "outcome_trace_select",
                "learning_trace_id",
                "last_learning_result",
                "fairness_check_result",
            ):
                st.session_state.pop(key, None)
            st.session_state["nav_page"] = "Dashboard"
        st.session_state["_prev_active_domain"] = active_domain

        nav_options = (
            list(RECRUITMENT_NAV_PAGES)
            if active_domain == "recruitment"
            else list(NAV_PAGES)
        )
        if st.session_state.get("nav_page") not in nav_options:
            st.session_state["nav_page"] = "Dashboard"

        if active_domain == "recruitment":
            st.markdown(
                """<style>
                section[data-testid="stSidebar"] div[role="radiogroup"] label:nth-of-type(1) p::before { content: "🏠  "; }
                section[data-testid="stSidebar"] div[role="radiogroup"] label:nth-of-type(2) p::before { content: "✨  "; }
                section[data-testid="stSidebar"] div[role="radiogroup"] label:nth-of-type(3) p::before { content: "🏆  "; }
                section[data-testid="stSidebar"] div[role="radiogroup"] label:nth-of-type(4) p::before { content: "🔍  "; }
                section[data-testid="stSidebar"] div[role="radiogroup"] label:nth-of-type(5) p::before { content: "📋  "; }
                section[data-testid="stSidebar"] div[role="radiogroup"] label:nth-of-type(6) p::before { content: "📈  "; }
                section[data-testid="stSidebar"] div[role="radiogroup"] label:nth-of-type(7) p::before { content: "⚙️  "; }
                </style>""",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                """<style>
                section[data-testid="stSidebar"] div[role="radiogroup"] label:nth-of-type(1) p::before { content: "🏠  "; }
                section[data-testid="stSidebar"] div[role="radiogroup"] label:nth-of-type(2) p::before { content: "✨  "; }
                section[data-testid="stSidebar"] div[role="radiogroup"] label:nth-of-type(3) p::before { content: "🔍  "; }
                section[data-testid="stSidebar"] div[role="radiogroup"] label:nth-of-type(4) p::before { content: "📈  "; }
                section[data-testid="stSidebar"] div[role="radiogroup"] label:nth-of-type(5) p::before { content: "⚙️  "; }
                </style>""",
                unsafe_allow_html=True,
            )

        selected_page = st.radio(
            "Navigation",
            options=nav_options,
            key="nav_page",
            label_visibility="collapsed",
        )

        health_list = pipeline.router.get_health()
        provider_label, dot_color, status_text = _active_provider_info(health_list)

        st.markdown(
            f'<div style="margin-top:24px;padding:14px;border-radius:16px;'
            f'background:linear-gradient(135deg,#FFF7ED 0%,#FFEDD5 100%);'
            f'border:1px solid rgba(245,138,7,0.20);">'
            f'<div style="font-size:0.75rem;font-weight:700;color:{TOKENS["muted"]};'
            f'text-transform:uppercase;letter-spacing:0.04em;">LLM Status</div>'
            f'<div style="display:flex;align-items:center;gap:8px;margin-top:8px;">'
            f'<span style="width:9px;height:9px;border-radius:999px;background:{dot_color};'
            f'display:inline-block;flex-shrink:0;"></span>'
            f'<span style="font-size:0.95rem;font-weight:700;color:{TOKENS["ink"]};">'
            f"{html.escape(provider_label)}</span>"
            f'<span style="font-size:0.75rem;color:{TOKENS["muted"]};margin-left:auto;">'
            f"{html.escape(status_text)}</span>"
            f"</div>"
            f'<div style="font-size:0.74rem;color:{TOKENS["muted"]};margin-top:8px;">'
            f"Claude → Gemini → Offline</div>"
            f"</div>",
            unsafe_allow_html=True,
        )

        initials = _user_initials(user_name)
        role_label = "Talent & Audit Lead" if active_domain == "recruitment" else "Underwriting Analyst"
        st.markdown(
            f'<div style="margin-top:26px;padding-top:14px;border-top:1px solid rgba(17,24,39,0.08);'
            f'display:flex;align-items:center;gap:10px;">'
            f'<div style="width:36px;height:36px;border-radius:999px;background:{TOKENS["ink"]};'
            f'color:#FFFFFF;display:flex;align-items:center;justify-content:center;'
            f'font-size:0.82rem;font-weight:700;flex-shrink:0;">{html.escape(initials)}</div>'
            f'<div style="min-width:0;">'
            f'<div style="font-size:0.86rem;font-weight:700;color:{TOKENS["ink"]};'
            f'white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{html.escape(user_name)}</div>'
            f'<div style="font-size:0.73rem;color:{TOKENS["muted"]};">{html.escape(role_label)}</div>'
            f"</div></div>",
            unsafe_allow_html=True,
        )

    return active_domain, str(selected_page)


def _render_dashboard_page(
    repo: NirnayRepository,
    pipeline: NirnayPipeline,
    user_name: str,
) -> None:
    """Render Page 1: FinFlow-styled executive Dashboard."""
    pending_count = len(repo.list_pending_decisions())
    h_left, h_btn1, h_btn2, h_search, h_bell = st.columns(
        [2.3, 1.0, 1.15, 1.3, 0.35],
        vertical_alignment="center",
    )

    with h_left:
        st.markdown(
            f"<h1 style='font-size:1.65rem;font-weight:800;margin:0;color:{TOKENS['ink']};'>"
            f"{html.escape(get_greeting(user_name))}!</h1>"
            f"<p style='margin:2px 0 0 0;font-size:0.86rem;color:{TOKENS['muted']};'>"
            f"Here's how your decisions are performing today.</p>",
            unsafe_allow_html=True,
        )
    with h_btn1:
        if st.button("New Decision", key="dash_new_decision", use_container_width=True):
            _navigate_to("New Decision")
            st.rerun()
    with h_btn2:
        if st.button(
            "Simulate Outcomes",
            key="dash_simulate",
            type="primary",
            use_container_width=True,
        ):
            results = pipeline.simulate_pending_outcomes()
            st.session_state["last_simulation_results"] = results
            if results:
                st.session_state["last_learning_result"] = results[-1]
                st.session_state["learning_trace_id"] = results[-1]["trace"]["trace_id"]
                st.session_state["outcome_trace_select"] = results[-1]["trace"]["trace_id"]
                st.session_state["dash_sim_notice"] = (
                    "success",
                    f"Simulated {len(results)} pending outcome(s).",
                )
            else:
                st.session_state["dash_sim_notice"] = (
                    "info",
                    "No pending traces to simulate.",
                )
            st.rerun()
    with h_search:
        search_query = st.text_input(
            "Search cases",
            placeholder="Search cases...",
            label_visibility="collapsed",
            key="dash_search",
        )
    with h_bell:
        dot = (
            f'<span style="position:absolute;top:4px;right:6px;width:8px;height:8px;'
            f'border-radius:999px;background:{TOKENS["accent"]};"></span>'
            if pending_count > 0
            else ""
        )
        bell_tip = f"{pending_count} pending outcome(s)" if pending_count > 0 else "All outcomes resolved"
        st.markdown(
            f'<div title="{html.escape(bell_tip)}" style="position:relative;width:38px;height:38px;'
            f'border-radius:12px;background:#FFFFFF;box-shadow:{TOKENS["shadow"]};'
            f'display:flex;align-items:center;justify-content:center;font-size:1rem;">'
            f"🔔{dot}</div>",
            unsafe_allow_html=True,
        )

    notice = st.session_state.pop("dash_sim_notice", None)
    if notice:
        kind, msg = notice
        if kind == "success":
            st.success(msg)
        else:
            st.info(msg)

    st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)

    window = str(st.session_state.get("cvr_window", "All"))
    selected_case = st.session_state.get("dashboard_case_id")
    metrics = load_dashboard_metrics(
        repo,
        window=window,
        search_query=search_query,
        selected_case_id=selected_case,
    )
    kpis = metrics["kpis"]
    resolved_count = len(repo.list_resolved_decisions())

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        conf_delta = float(kpis["confidence_delta"])
        st.markdown(
            dark_card(
                title="Average Confidence",
                value=percent(kpis["average_confidence"]) if kpis["decisions_audited"] > 0 else "—",
                subtitle=f"Across {kpis['decisions_audited']} audited decisions",
                delta_text=points(conf_delta) if kpis["decisions_audited"] >= 2 else None,
                delta_tone="green" if conf_delta >= 0 else "red",
                spark_values=kpis["sparkline_points"],
                tooltip="Mean calibrated confidence across all audited decisions.",
                icon="🛡️",
            ),
            unsafe_allow_html=True,
        )
    with k2:
        auto_share = float(kpis["auto_resolved_share"])
        st.markdown(
            kpi_card(
                title="Decisions Audited",
                value=f"{kpis['decisions_audited']}",
                subtitle=f"{kpis['auto_resolved_count']} Auto · {kpis['escalated_count']} Escalated",
                progress_ratio=auto_share,
                progress_caption=f"{percent(auto_share)} Auto-Resolved",
                tooltip="Total audited decisions and auto-resolved vs escalated share.",
                icon="📊",
            ),
            unsafe_allow_html=True,
        )
    with k3:
        acc_delta = float(kpis["accuracy_delta"])
        st.markdown(
            kpi_card(
                title="Prediction Accuracy",
                value=percent(kpis["prediction_accuracy"]) if resolved_count > 0 else "—",
                subtitle="On resolved outcomes" if resolved_count > 0 else "No resolved outcomes yet",
                delta_text=points(acc_delta) if resolved_count >= 2 else None,
                delta_tone="green" if acc_delta >= 0 else "red",
                tooltip="Share of resolved cases where predicted outcome matched actual outcome.",
                icon="🎯",
            ),
            unsafe_allow_html=True,
        )
    with k4:
        st.markdown(
            kpi_card(
                title="Calibration Error",
                value=brier_percent(kpis["calibration_error"]) if resolved_count > 0 else "—",
                subtitle=(
                    f"Before → After: {kpis['calibration_error_note']}"
                    if resolved_count > 0
                    else "Awaiting resolved outcomes"
                ),
                tooltip=TOOLTIPS["calibration_error"],
                icon="⚖️",
            ),
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:14px;'></div>", unsafe_allow_html=True)

    left_col, right_col = st.columns([1.85, 1.0])

    with left_col:
        with st.container(border=True):
            c_title, c_seg = st.columns([1.6, 1.0], vertical_alignment="center")
            with c_title:
                st.markdown(
                    f"<div style='font-size:1.05rem;font-weight:700;color:{TOKENS['ink']};'>"
                    f"Confidence vs Reality</div>"
                    f"<div style='font-size:0.78rem;color:{TOKENS['muted']};'>"
                    f"Predicted confidence vs actual accuracy across batches</div>",
                    unsafe_allow_html=True,
                )
            with c_seg:
                st.radio(
                    "Window",
                    options=["Last 50", "Last 100", "All"],
                    index=["Last 50", "Last 100", "All"].index(window if window in ("Last 50", "Last 100", "All") else "All"),
                    horizontal=True,
                    label_visibility="collapsed",
                    key="cvr_window",
                )

            batches = metrics["confidence_vs_reality"]["batches"]
            if batches:
                cvr_fig = _build_confidence_vs_reality_figure(batches)
                st.plotly_chart(cvr_fig, use_container_width=True, config={"displayModeBar": False})
            else:
                st.info("No resolved outcomes yet. Record or simulate outcomes to plot Confidence vs Reality.")

        with st.container(border=True):
            r_title, r_link = st.columns([3.2, 1.0], vertical_alignment="center")
            with r_title:
                st.markdown(
                    f"<div style='font-size:1.05rem;font-weight:700;color:{TOKENS['ink']};'>"
                    f"Recent Decisions</div>",
                    unsafe_allow_html=True,
                )
            with r_link:
                if st.button("View All", key="dash_view_all", use_container_width=True):
                    _navigate_to("Audit Trail")
                    st.rerun()

            recent_rows = metrics["recent_decisions"]
            if recent_rows:
                for row in recent_rows:
                    row_col, open_col = st.columns([4.6, 1.0], vertical_alignment="center")
                    with row_col:
                        st.markdown(
                            list_row(
                                case_id=row["case_id"],
                                applicant_name=row["applicant_name"],
                                decision=row["decision"],
                                decision_label=row["decision_label"],
                                confidence_pct=percent(row["confidence"]),
                                relative_time_str=row["relative_time"],
                            ),
                            unsafe_allow_html=True,
                        )
                    with open_col:
                        if st.button("Open", key=f"dash_open_{row['trace_id']}", use_container_width=True):
                            st.session_state["active_trace_id"] = row["trace_id"]
                            st.session_state["audit_trace_select"] = row["trace_id"]
                            _navigate_to("Audit Trail")
                            st.rerun()
            else:
                st.info("No decisions found. Run a New Decision or clear the search filter.")

    with right_col:
        chk = metrics["audit_checklist"]
        chk_title = f"Audit Checklist · {chk['case_id']}" if chk.get("case_id") else "Audit Checklist"
        st.markdown(
            checklist(
                title=chk_title,
                steps=chk["steps"],
                completed_count=chk["completed_count"],
                total_count=chk["total_count"],
            ),
            unsafe_allow_html=True,
        )

        st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)

        with st.container(border=True):
            st.markdown(
                f"<div style='font-size:1.05rem;font-weight:700;color:{TOKENS['ink']};'>"
                f"Error Attribution</div>"
                f"<div style='font-size:0.78rem;color:{TOKENS['muted']};margin-bottom:4px;'>"
                f"Top error drivers across misclassified cases</div>",
                unsafe_allow_html=True,
            )
            err = metrics["error_attribution_donut"]
            st.plotly_chart(
                donut(err["total_errors"], err["top_categories"]),
                use_container_width=True,
                config={"displayModeBar": False},
            )
            if err["top_categories"]:
                for cat in err["top_categories"]:
                    st.markdown(
                        f"<div style='display:flex;justify-content:space-between;font-size:0.82rem;"
                        f"padding:3px 0;color:{TOKENS['ink']};'>"
                        f"<span>{html.escape(str(cat['label']))}</span>"
                        f"<span style='font-weight:700;'>{percent(cat['share'])} ({cat['count']})</span>"
                        f"</div>",
                        unsafe_allow_html=True,
                    )

        st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)
        st.markdown(evidence_sources_card(metrics["evidence_sources"]), unsafe_allow_html=True)


def _render_new_decision_page(repo: NirnayRepository, pipeline: NirnayPipeline) -> None:
    """Render Page 2: Demo/Custom decision runner with confidence ring and reasoning path."""
    _page_header(
        "New Decision",
        "Run an auditable underwriting decision on a demo case or custom applicant.",
    )

    with st.container(border=True):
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
            else:
                st.warning("Demo case not found in database. Visit Settings to reseed the database.")
            if st.button("Run Decision", type="primary", disabled=case is None):
                trace = pipeline.run_decision(selected_case_id)
                st.session_state["active_trace_id"] = trace["trace_id"]
                st.session_state["audit_trace_select"] = trace["trace_id"]
                st.session_state["dashboard_case_id"] = selected_case_id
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
                    st.session_state["dashboard_case_id"] = case_id

    active_trace_id = st.session_state.get("active_trace_id")
    trace = repo.get_decision_trace(active_trace_id) if active_trace_id else None
    if trace is None:
        all_traces = _list_all_traces(repo)
        trace = all_traces[0] if all_traces else None

    if not trace:
        st.info("No decisions recorded yet. Run a Demo Case or Custom Applicant above.")
        return

    case = repo.get_case(trace["case_id"])
    uncertainty = trace.get("uncertainty") or {}
    final_conf = float(uncertainty.get("final_confidence", 0.0))
    llm_conf = float(uncertainty.get("llm_stated", 0.0))
    gap = llm_conf - final_conf
    decision_str = str(trace.get("decision") or "")

    with st.container(border=True):
        c_left, c_ring, c_meta = st.columns([1.2, 1.0, 2.0], vertical_alignment="center")
        with c_left:
            st.markdown("**Decision**")
            st.markdown(badge(value_label(decision_str), tone=_decision_tone(decision_str)), unsafe_allow_html=True)
            st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)
            st.markdown("**Predicted Outcome**")
            pred_label = value_label(trace.get("predicted_outcome"))
            pred_tone = "green" if trace.get("predicted_outcome") == "repaid" else "neutral"
            st.markdown(badge(pred_label, tone=pred_tone), unsafe_allow_html=True)
        with c_ring:
            st.markdown(confidence_ring(final_conf, label="Calibrated Confidence"), unsafe_allow_html=True)
        with c_meta:
            m1, m2 = st.columns(2)
            m1.metric("LLM-Stated Confidence", percent(llm_conf), delta=f"Gap: {points(gap)}", delta_color="off")
            m2.metric("Provider", value_label(trace.get("provider_used")))
            amount_str = format_inr(case["requested_amount"]) if case else "—"
            name_str = case["applicant_name"] if case else trace["case_id"]
            decided_str = format_datetime(trace.get("timestamp"))
            st.caption(
                f"Trace: `{trace['trace_id']}` · Case: `{trace['case_id']}` ({name_str}, {amount_str}) · "
                f"Decided: {decided_str}"
            )
            st.caption(
                f"Conflicts: {len(trace.get('conflicts') or [])} · "
                f"Missing Info: {len(trace.get('missing_info') or [])} · "
                f"Policy Checks: {len(trace.get('policy_checks') or [])}"
            )
            if st.button("Open in Audit Trail", key="new_dec_open_audit"):
                st.session_state["audit_trace_select"] = trace["trace_id"]
                _navigate_to("Audit Trail")
                st.rerun()

        st.markdown("#### Reasoning Path")
        steps = trace.get("reasoning_path") or []
        if steps:
            for step in steps:
                desc = clean_display_text(step.get("description") or step.get("claim") or "")
                st.markdown(f"- **Step {step.get('step', '?')}:** {desc}")
        else:
            st.caption("No reasoning steps recorded on this trace.")


def _render_audit_trail_page(repo: NirnayRepository) -> None:
    """Render Page 3: Provenance table, interactive graph, conflicts, policy, formula, JSON."""
    _page_header(
        "Audit Trail",
        "Inspect evidence provenance, conflict gates, policy checks, and calibrated confidence math.",
    )
    traces = _list_all_traces(repo)
    if not traces:
        st.info("No decision traces available yet. Run a decision in New Decision.")
        return

    trace_ids = [str(t["trace_id"]) for t in traces]
    default_id = st.session_state.get("active_trace_id")
    fallback_id = default_id if default_id in trace_ids else trace_ids[0]
    if st.session_state.get("audit_trace_select") not in trace_ids:
        st.session_state["audit_trace_select"] = fallback_id

    with st.container(border=True):
        selected_id = st.selectbox(
            "Select Trace to Inspect",
            options=trace_ids,
            key="audit_trace_select",
        )
    trace = repo.get_decision_trace(selected_id)
    if not trace:
        st.warning("Selected trace not found.")
        return

    with st.container(border=True):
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

    with st.container(border=True):
        st.markdown("#### Evidence & Policy Graph")
        fig = _build_evidence_graph_figure(trace.get("evidence_graph") or {})
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

    col_left, col_right = st.columns(2)
    with col_left:
        with st.container(border=True):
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
        with st.container(border=True):
            st.markdown("#### Missing Information Checklist")
            missing = {str(m) for m in (trace.get("missing_info") or [])}
            for ev_type, _, label in REQUIRED_EVIDENCE_META:
                if ev_type in missing:
                    st.markdown(f"- ❌ **{label}** — *Missing*")
                else:
                    st.markdown(f"- ✅ {label}")

    with st.container(border=True):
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

    with st.container(border=True):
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

    with st.container(border=True):
        st.download_button(
            label="Download Trace JSON",
            data=json.dumps(trace, indent=2),
            file_name=f"{trace['trace_id']}.json",
            mime="application/json",
        )
        with st.expander("Raw JSON Trace"):
            st.caption(f"Decision: {value_label(trace.get('decision'))}, Confidence: {percent(final_c)}")
            st.json(trace)


def _render_outcomes_page(
    repo: NirnayRepository,
    pipeline: NirnayPipeline,
    domain: str = "loans",
) -> None:
    """Render Page 4: Outcome resolution, error attribution, and Beta/Brier deltas."""
    _page_header(
        "Outcomes & Learning",
        "Record actual outcomes, inspect error attribution, and track Bayesian reliability updates.",
    )
    traces = _list_all_traces(repo, domain=domain)
    if not traces:
        st.info("No decision traces found. Run a decision first.")
        return

    trace_ids = [str(t["trace_id"]) for t in traces]
    default_seed = "TRACE-REC-F-SEED" if domain == "recruitment" else "TRACE-CASE-E-SEED"
    preferred = st.session_state.get("learning_trace_id") or default_seed
    fallback_id = preferred if preferred in trace_ids else trace_ids[0]
    if st.session_state.get("outcome_trace_select") not in trace_ids:
        st.session_state["outcome_trace_select"] = fallback_id

    with st.container(border=True):
        sel_col, sim_col = st.columns([3.0, 1.2], vertical_alignment="bottom")
        with sel_col:
            selected_id = st.selectbox(
                "Select Trace",
                options=trace_ids,
                key="outcome_trace_select",
            )
        with sim_col:
            if st.button("Simulate Pending Outcomes", use_container_width=True):
                results = pipeline.simulate_pending_outcomes(domain=domain)
                st.session_state["last_simulation_results"] = results
                if results:
                    st.session_state["last_learning_result"] = results[-1]
                    st.session_state["learning_trace_id"] = results[-1]["trace"]["trace_id"]
                    st.session_state["outcome_trace_select"] = results[-1]["trace"]["trace_id"]
                    st.success(f"Resolved {len(results)} pending trace(s).")
                    st.rerun()
                else:
                    st.info("No pending traces to simulate.")

    trace = repo.get_decision_trace(selected_id)
    if not trace:
        return

    actual = trace.get("actual_outcome")
    predicted = trace.get("predicted_outcome")

    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown(
            kpi_card(
                title="Case & Decision",
                value=value_label(trace["decision"]),
                subtitle=f"Case: {trace['case_id']}",
                icon="📋",
            ),
            unsafe_allow_html=True,
        )
    with col2:
        st.markdown(
            kpi_card(
                title="Predicted Outcome",
                value=value_label(predicted),
                subtitle="Model expectation",
                icon="🔮",
            ),
            unsafe_allow_html=True,
        )
    with col3:
        st.markdown(
            kpi_card(
                title="Actual Outcome",
                value=value_label(actual) if actual else "Pending",
                subtitle="Observed repayment result" if actual else "Awaiting resolution",
                icon="✅" if actual else "⏳",
            ),
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)

    with st.container(border=True):
        if actual is None:
            st.info(
                "This trace is pending outcome resolution. Record an actual outcome below "
                "or click Simulate Pending Outcomes."
            )
            outcome_options = (
                ["strong", "meets", "below", "left_early"]
                if domain == "recruitment"
                else ["defaulted", "repaid"]
            )
            chosen_outcome = st.radio(
                "Actual Outcome",
                options=outcome_options,
                format_func=value_label,
                horizontal=True,
            )
            if st.button("Record Actual Outcome", type="primary"):
                result = pipeline.record_outcome(selected_id, chosen_outcome)
                st.session_state["last_learning_result"] = result
                st.session_state["learning_trace_id"] = selected_id
                st.rerun()
        else:
            if predicted == actual:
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

    with st.container(border=True):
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
            sources = list(repo.get_sources(domain=domain).values())
            if sources:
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
            else:
                st.info("No evidence sources registered in database.")


def _render_settings_page(
    settings: Settings,
    pipeline: NirnayPipeline,
) -> None:
    """Render Page 5: Provider status (no secrets), model config, timezone, and DB reseed."""
    _page_header(
        "Settings",
        "LLM provider health, configured models, display timezone, and demo database controls.",
    )

    health_list = pipeline.router.get_health()
    by_provider = {str(h.get("provider") or ""): h for h in health_list}
    claude_h = by_provider.get("anthropic") or {}
    gemini_h = by_provider.get("gemini") or {}

    c1, c2 = st.columns(2)
    with c1:
        claude_ready = bool(claude_h.get("configured"))
        st.markdown(
            kpi_card(
                title="Claude Provider",
                value="Configured" if claude_ready else "Not Configured",
                subtitle=f"Model: {settings.claude_model}",
                delta_text=value_label(str(claude_h.get("status") or ("ready" if claude_ready else "unconfigured"))),
                delta_tone="green" if claude_ready else "neutral",
                icon="🤖",
            ),
            unsafe_allow_html=True,
        )
    with c2:
        gemini_ready = bool(gemini_h.get("configured"))
        st.markdown(
            kpi_card(
                title="Gemini Provider",
                value="Configured" if gemini_ready else "Not Configured",
                subtitle=f"Model: {settings.gemini_model}",
                delta_text=value_label(str(gemini_h.get("status") or ("ready" if gemini_ready else "unconfigured"))),
                delta_tone="green" if gemini_ready else "neutral",
                icon="✨",
            ),
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)

    with st.container(border=True):
        st.markdown("#### Runtime Configuration")
        display_tz = os.getenv("DISPLAY_TIMEZONE", "Asia/Kolkata") or "Asia/Kolkata"
        r1, r2, r3, r4 = st.columns(4)
        r1.metric("Display Timezone", display_tz)
        r2.metric("Confidence Threshold", percent(settings.confidence_threshold))
        r3.metric("LLM Timeout", f"{settings.llm_timeout_seconds:.0f}s")
        r4.metric("Default Domain", value_label(settings.default_domain))
        st.caption("Fallback chain: Claude → Gemini → Offline. API keys are never displayed in the UI.")

    with st.container(border=True):
        st.markdown("#### Demo Database Controls")
        st.caption(
            "Reset and reseed the SQLite database with Loan Cases A–E, Recruitment Cases A–J, "
            "and historical calibration traces."
        )
        if st.button("Reseed Mock Database", type="primary"):
            seed_database(settings.db_path, reset=True)
            for key in (
                "active_trace_id",
                "audit_trace_select",
                "outcome_trace_select",
                "learning_trace_id",
                "last_learning_result",
                "last_simulation_results",
                "dashboard_case_id",
                "rec_dashboard_case_id",
                "fairness_check_result",
            ):
                st.session_state.pop(key, None)
            st.success("Database reseeded with demo cases and historical calibration data.")
            st.rerun()


def main() -> None:
    """Entrypoint for the Nirnay Streamlit application."""
    st.set_page_config(
        page_title="Nirnay — Auditable Decision Engine",
        page_icon="🛡️",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_theme()

    if "pending_nav_page" in st.session_state:
        st.session_state["nav_page"] = st.session_state.pop("pending_nav_page")

    settings = load_settings()
    repo = ensure_seeded_database(settings.db_path)
    pipeline = NirnayPipeline(repo=repo, settings=settings)
    user_name = os.getenv("DEMO_USER_NAME", "Analyst") or "Analyst"

    active_domain, page = _render_sidebar(
        pipeline,
        user_name,
        default_domain=settings.default_domain,
    )

    if active_domain == "recruitment":
        if page == "Dashboard":
            render_recruitment_dashboard(
                repo,
                pipeline,
                user_name,
                _navigate_to,
                _build_confidence_vs_reality_figure,
            )
        elif page == "New Screening":
            render_new_screening(repo, pipeline, settings, _navigate_to)
        elif page == "Candidate Ranking":
            render_candidate_ranking(repo, pipeline, _navigate_to)
        elif page == "Audit Trail":
            render_recruitment_audit_trail(repo, pipeline, _build_evidence_graph_figure)
        elif page == "Decision Review":
            render_decision_review(repo, pipeline)
        elif page == "Outcomes & Learning":
            _render_outcomes_page(repo, pipeline, domain="recruitment")
        elif page == "Settings":
            _render_settings_page(settings, pipeline)
    else:
        if page == "Dashboard":
            _render_dashboard_page(repo, pipeline, user_name)
        elif page == "New Decision":
            _render_new_decision_page(repo, pipeline)
        elif page == "Audit Trail":
            _render_audit_trail_page(repo)
        elif page == "Outcomes & Learning":
            _render_outcomes_page(repo, pipeline, domain="loans")
        elif page == "Settings":
            _render_settings_page(settings, pipeline)


if __name__ == "__main__":
    main()
