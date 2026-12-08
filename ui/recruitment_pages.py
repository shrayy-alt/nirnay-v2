"""Recruitment domain Streamlit page renderers for Nirnay."""

from __future__ import annotations

import html
import json
from typing import Any, Callable

import streamlit as st

from src.config import Settings
from src.db.repository import NirnayRepository
from src.domains.recruitment import (
    DEFAULT_RUBRIC_V1,
    build_candidate_summary,
    render_candidate_summary_html,
)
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
from ui.theme import TOKENS, get_greeting

RECRUITMENT_NAV_PAGES: tuple[str, ...] = (
    "Dashboard",
    "New Screening",
    "Candidate Ranking",
    "Audit Trail",
    "Decision Review",
    "Outcomes & Learning",
    "Settings",
)

RECRUITMENT_REQUIRED_EVIDENCE_META: list[tuple[str, str]] = [
    ("resume", "Candidate Resume"),
    ("coding_test", "Coding Test"),
    ("employment_verification", "Employment Verification"),
    ("education_verification", "Education Verification"),
    ("interview_scorecard", "Interview Scorecard"),
]

_CRITERION_EVIDENCE_MAP: dict[str, tuple[str, ...]] = {
    "Programming": ("coding_test", "portfolio_repos", "interview_scorecard"),
    "Experience": ("employment_verification", "reference_checks", "interview_scorecard", "portfolio_repos"),
    "Education": ("education_verification",),
    "Communication": ("interview_scorecard", "reference_checks"),
}


def _rec_decision_tone(decision: str) -> str:
    return {
        "RECOMMENDED": "green",
        "NOT_RECOMMENDED": "red",
        "NEEDS_REVIEW": "amber",
    }.get(decision, "neutral")


def _page_header(title: str, subtitle: str) -> None:
    st.markdown(
        f"<h1 style='font-size:1.65rem;font-weight:800;margin:0;color:{TOKENS['ink']};'>"
        f"{html.escape(title)}</h1>"
        f"<p style='margin:2px 0 14px 0;font-size:0.88rem;color:{TOKENS['muted']};'>"
        f"{html.escape(subtitle)}</p>",
        unsafe_allow_html=True,
    )


def _list_recruitment_traces(repo: NirnayRepository) -> list[dict[str, Any]]:
    return [
        *repo.list_pending_decisions(domain="recruitment"),
        *repo.list_resolved_decisions(domain="recruitment"),
    ]


def _render_fairness_check_panel(result: dict[str, Any]) -> None:
    trace_h = result["trace_h"]
    trace_i = result["trace_i"]
    dec_h = str(trace_h.get("decision") or "")
    dec_i = str(trace_i.get("decision") or "")
    match_h = trace_h.get("overall_match")
    match_i = trace_i.get("overall_match")
    scores_h = trace_h.get("scores") or {}
    scores_i = trace_i.get("scores") or {}
    identical = dec_h == dec_i and match_h == match_i and scores_h == scores_i

    with st.container(border=True):
        st.markdown("#### Fairness Check — Blind Twin Test (REC-H vs REC-I)")
        if identical:
            st.success(
                "Fairness Check Passed: Identical scores and decisions for twin candidates "
                "REC-H and REC-I with protected attributes stripped."
            )
        else:
            st.error("Fairness Check Mismatch: Twin candidates produced different outputs.")

        c_left, c_right = st.columns(2)
        for col, label, tr in (
            (c_left, "REC-H (Aarav Sharma · IIT Delhi)", trace_h),
            (c_right, "REC-I (Zoya Khan · Regional Technical University)", trace_i),
        ):
            with col:
                dec = str(tr.get("decision") or "")
                conf = float((tr.get("uncertainty") or {}).get("final_confidence", 0.0))
                st.markdown(f"**{label}**")
                st.markdown(
                    badge(value_label(dec), tone=_rec_decision_tone(dec)),
                    unsafe_allow_html=True,
                )
                st.caption(
                    f"Overall Match: {tr.get('overall_match', '—')}% · "
                    f"Confidence: {percent(conf)}"
                )
                score_parts = [
                    f"{k}: {int(round(float(v)))}/100"
                    for k, v in (tr.get("scores") or {}).items()
                ]
                if score_parts:
                    st.caption("Scores: " + " · ".join(score_parts))
                excluded = [value_label(f) for f in (tr.get("excluded_fields") or [])]
                st.caption(
                    "Stripped before LLM: " + (", ".join(excluded) if excluded else "None")
                )


def render_recruitment_dashboard(
    repo: NirnayRepository,
    pipeline: NirnayPipeline,
    user_name: str,
    navigate_to: Callable[[str], None],
    cvr_fig_fn: Callable[[list[dict[str, Any]]], Any],
) -> None:
    """Render Recruitment Page 1: Executive Dashboard with Fairness Check."""
    pending_count = len(repo.list_pending_decisions(domain="recruitment"))
    h_left, h_btn1, h_btn2, h_btn3, h_search, h_bell = st.columns(
        [2.0, 0.95, 1.05, 1.05, 1.15, 0.35],
        vertical_alignment="center",
    )

    with h_left:
        st.markdown(
            f"<h1 style='font-size:1.65rem;font-weight:800;margin:0;color:{TOKENS['ink']};'>"
            f"{html.escape(get_greeting(user_name))}!</h1>"
            f"<p style='margin:2px 0 0 0;font-size:0.86rem;color:{TOKENS['muted']};'>"
            f"Here's how your candidate screenings are performing today.</p>",
            unsafe_allow_html=True,
        )
    with h_btn1:
        if st.button("New Screening", key="rec_dash_new_screening", use_container_width=True):
            navigate_to("New Screening")
            st.rerun()
    with h_btn2:
        if st.button(
            "Simulate Outcomes",
            key="rec_dash_simulate",
            type="primary",
            use_container_width=True,
        ):
            results = pipeline.simulate_pending_outcomes(domain="recruitment")
            st.session_state["last_simulation_results"] = results
            if results:
                st.session_state["last_learning_result"] = results[-1]
                st.session_state["learning_trace_id"] = results[-1]["trace"]["trace_id"]
                st.session_state["outcome_trace_select"] = results[-1]["trace"]["trace_id"]
                st.session_state["rec_dash_notice"] = (
                    "success",
                    f"Simulated {len(results)} pending recruitment outcome(s).",
                )
            else:
                st.session_state["rec_dash_notice"] = (
                    "info",
                    "No pending recruitment traces to simulate.",
                )
            st.rerun()
    with h_btn3:
        if st.button("Run Fairness Check", key="rec_dash_fairness", use_container_width=True):
            trace_h = pipeline.run_decision("REC-H")
            trace_i = pipeline.run_decision("REC-I")
            st.session_state["fairness_check_result"] = {
                "trace_h": trace_h,
                "trace_i": trace_i,
            }
            st.rerun()
    with h_search:
        search_query = st.text_input(
            "Search candidates",
            placeholder="Search candidates...",
            label_visibility="collapsed",
            key="rec_dash_search",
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

    notice = st.session_state.pop("rec_dash_notice", None)
    if notice:
        kind, msg = notice
        if kind == "success":
            st.success(msg)
        else:
            st.info(msg)

    fairness_res = st.session_state.get("fairness_check_result")
    if fairness_res:
        _render_fairness_check_panel(fairness_res)

    st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)

    window = str(st.session_state.get("rec_cvr_window", "All"))
    selected_case = st.session_state.get("rec_dashboard_case_id")
    metrics = load_dashboard_metrics(
        repo,
        window=window,
        search_query=search_query,
        selected_case_id=selected_case,
        domain="recruitment",
    )
    kpis = metrics["kpis"]
    resolved_count = len(repo.list_resolved_decisions(domain="recruitment"))

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        conf_delta = float(kpis["confidence_delta"])
        st.markdown(
            dark_card(
                title="Average Confidence",
                value=percent(kpis["average_confidence"]) if kpis["decisions_audited"] > 0 else "—",
                subtitle=f"Across {kpis['decisions_audited']} screened candidates",
                delta_text=points(conf_delta) if kpis["decisions_audited"] >= 2 else None,
                delta_tone="green" if conf_delta >= 0 else "red",
                spark_values=kpis["sparkline_points"],
                tooltip="Mean calibrated confidence across all recruitment screenings.",
                icon="🛡️",
            ),
            unsafe_allow_html=True,
        )
    with k2:
        auto_share = float(kpis["auto_resolved_share"])
        st.markdown(
            kpi_card(
                title="Candidates Screened",
                value=f"{kpis['decisions_audited']}",
                subtitle=f"{kpis['auto_resolved_count']} Auto · {kpis['escalated_count']} Needs Review",
                progress_ratio=auto_share,
                progress_caption=f"{percent(auto_share)} Auto-Screened",
                tooltip="Total candidates screened and auto-decided vs flagged for review.",
                icon="📊",
            ),
            unsafe_allow_html=True,
        )
    with k3:
        acc_delta = float(kpis["accuracy_delta"])
        st.markdown(
            kpi_card(
                title="Recommendation Accuracy",
                value=percent(kpis["prediction_accuracy"]) if resolved_count > 0 else "—",
                subtitle="On resolved hires" if resolved_count > 0 else "No resolved outcomes yet",
                delta_text=points(acc_delta) if resolved_count >= 2 else None,
                delta_tone="green" if acc_delta >= 0 else "red",
                tooltip="Share of resolved hires where predicted outcome matched actual performance.",
                icon="🎯",
            ),
            unsafe_allow_html=True,
        )
    with k4:
        st.markdown(
            kpi_card(
                title="Override Rate",
                value=percent(kpis["override_rate"]) if kpis["decisions_audited"] > 0 else "—",
                subtitle=f"{kpis['override_count']} of {kpis['decisions_audited']} overridden",
                tooltip="Fraction of screened candidates where a recruiter overrode the AI recommendation.",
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
                    f"Predicted confidence vs actual hire performance across batches</div>",
                    unsafe_allow_html=True,
                )
            with c_seg:
                st.radio(
                    "Window",
                    options=["Last 50", "Last 100", "All"],
                    index=["Last 50", "Last 100", "All"].index(
                        window if window in ("Last 50", "Last 100", "All") else "All"
                    ),
                    horizontal=True,
                    label_visibility="collapsed",
                    key="rec_cvr_window",
                )

            batches = metrics["confidence_vs_reality"]["batches"]
            if batches:
                st.plotly_chart(cvr_fig_fn(batches), use_container_width=True, config={"displayModeBar": False})
            else:
                st.info("No resolved recruitment outcomes yet.")

        with st.container(border=True):
            r_title, r_link = st.columns([3.2, 1.0], vertical_alignment="center")
            with r_title:
                st.markdown(
                    f"<div style='font-size:1.05rem;font-weight:700;color:{TOKENS['ink']};'>"
                    f"Recent Decisions</div>",
                    unsafe_allow_html=True,
                )
            with r_link:
                if st.button("View All", key="rec_dash_view_all", use_container_width=True):
                    navigate_to("Audit Trail")
                    st.rerun()

            recent_rows = metrics["recent_decisions"]
            if recent_rows:
                for row in recent_rows:
                    row_col, open_col = st.columns([4.6, 1.0], vertical_alignment="center")
                    with row_col:
                        match_val = row.get("overall_match")
                        match_str = f"{int(round(float(match_val)))}% Match" if match_val is not None else None
                        st.markdown(
                            list_row(
                                case_id=row["case_id"],
                                applicant_name=row["applicant_name"],
                                decision=row["decision"],
                                decision_label=row["decision_label"],
                                confidence_pct=percent(row["confidence"]),
                                relative_time_str=row["relative_time"],
                                subtitle_extra=str(row.get("job_id") or "") or None,
                                match_pct=match_str,
                            ),
                            unsafe_allow_html=True,
                        )
                    with open_col:
                        if st.button("Open", key=f"rec_dash_open_{row['trace_id']}", use_container_width=True):
                            st.session_state["active_trace_id"] = row["trace_id"]
                            st.session_state["audit_trace_select"] = row["trace_id"]
                            navigate_to("Audit Trail")
                            st.rerun()
            else:
                st.info("No screenings found. Run a New Screening or clear the search filter.")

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
                f"Top error drivers across misclassified hires</div>",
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


def render_new_screening(
    repo: NirnayRepository,
    pipeline: NirnayPipeline,
    settings: Settings,
    navigate_to: Callable[[str], None],
) -> None:
    """Render Recruitment Page 2: Existing Candidate or Paste Resume screening."""
    _page_header(
        "New Screening",
        "Run an auditable blind screening on a candidate profile or paste a resume.",
    )

    jobs = repo.list_jobs()
    job_map = {str(j["job_id"]): j for j in jobs}
    job_ids = list(job_map.keys())
    all_cases = repo.list_cases(domain="recruitment")

    with st.container(border=True):
        mode = st.radio(
            "Screening Mode",
            options=["Existing Candidate", "Paste Resume"],
            horizontal=True,
            key="rec_screening_mode",
        )

        if mode == "Existing Candidate":
            if not job_ids:
                st.warning("No job requisitions found. Visit Settings to reseed the database.")
            else:
                selected_job_id = st.selectbox(
                    "Select Job Requisition",
                    options=job_ids,
                    format_func=lambda jid: f"{jid} — {job_map[jid]['title']}",
                    key="rec_screen_job",
                )
                job_cases = [c for c in all_cases if c.get("job_id") == selected_job_id]
                if not job_cases:
                    st.info("No candidates found for this job.")
                else:
                    case_map = {str(c["case_id"]): c for c in job_cases}
                    selected_cid = st.selectbox(
                        "Select Candidate",
                        options=list(case_map.keys()),
                        format_func=lambda cid: f"{cid} — {case_map[cid]['applicant_name']}",
                        key="rec_screen_candidate",
                    )
                    if st.button("Run Screening", type="primary", key="rec_run_existing"):
                        trace = pipeline.run_decision(selected_cid)
                        st.session_state["active_trace_id"] = trace["trace_id"]
                        st.session_state["audit_trace_select"] = trace["trace_id"]
                        st.session_state["rec_dashboard_case_id"] = selected_cid
        else:
            has_online_llm = bool(settings.anthropic_api_key or settings.gemini_api_key)
            if not has_online_llm:
                st.warning(
                    "Online LLM Required: Pasting an unstructured resume requires a configured "
                    "Claude or Gemini API key. Please add one in your environment or use Existing Candidate mode."
                )
            with st.form("rec_paste_resume_form"):
                selected_job_id = st.selectbox(
                    "Target Job Requisition",
                    options=job_ids or ["JOB-CPP-01"],
                    format_func=lambda jid: f"{jid} — {job_map[jid]['title']}" if jid in job_map else jid,
                )
                cand_name = st.text_input("Candidate Name", value="Aditi Kulkarni")
                resume_text = st.text_area(
                    "Paste Resume Text",
                    height=160,
                    placeholder="Paste candidate resume summary, skills, experience, and education...",
                )
                submitted = st.form_submit_button(
                    "Screen Pasted Resume",
                    type="primary",
                    disabled=not has_online_llm,
                )
                if submitted and has_online_llm:
                    job = job_map.get(selected_job_id) or {}
                    case_id = repo.create_custom_case(
                        {
                            "domain": "recruitment",
                            "job_id": selected_job_id,
                            "applicant_name": cand_name.strip() or "Custom Candidate",
                            "requested_amount": 0,
                            "currency": "INR",
                            "purpose": job.get("title") or "Recruitment Screening",
                            "must_haves": job.get("must_haves") or [],
                            "rubric": job.get("rubric") or DEFAULT_RUBRIC_V1,
                            "is_demo": 0,
                        },
                        [
                            {
                                "source_name": "resume",
                                "evidence_type": "resume",
                                "content": {
                                    "applicant_name": cand_name.strip() or "Custom Candidate",
                                    "raw_text": resume_text.strip(),
                                    "work_eligibility": True,
                                },
                            }
                        ],
                    )
                    trace = pipeline.run_decision(case_id)
                    st.session_state["active_trace_id"] = trace["trace_id"]
                    st.session_state["audit_trace_select"] = trace["trace_id"]
                    st.session_state["rec_dashboard_case_id"] = case_id

    active_id = st.session_state.get("active_trace_id")
    trace = repo.get_decision_trace(active_id) if active_id else None
    if trace and trace.get("domain") != "recruitment":
        trace = None
    if trace is None:
        rec_traces = _list_recruitment_traces(repo)
        trace = rec_traces[0] if rec_traces else None

    if not trace:
        st.info("No recruitment screenings recorded yet. Run one above.")
        return

    case = repo.get_case(trace["case_id"])
    uncertainty = trace.get("uncertainty") or {}
    final_conf = float(uncertainty.get("final_confidence", 0.0))
    llm_conf = float(uncertainty.get("llm_stated", 0.0))
    decision_str = str(trace.get("decision") or "")
    overall_match = trace.get("overall_match")

    with st.container(border=True):
        c_left, c_ring, c_meta = st.columns([1.2, 1.0, 2.0], vertical_alignment="center")
        with c_left:
            st.markdown("**Decision**")
            st.markdown(
                badge(value_label(decision_str), tone=_rec_decision_tone(decision_str)),
                unsafe_allow_html=True,
            )
            st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)
            st.markdown("**Overall Match**")
            st.markdown(
                f"<div style='font-size:1.6rem;font-weight:800;color:{TOKENS['ink']};'>"
                f"{int(round(float(overall_match))) if overall_match is not None else '—'}%</div>",
                unsafe_allow_html=True,
            )
        with c_ring:
            st.markdown(confidence_ring(final_conf, label="Calibrated Confidence"), unsafe_allow_html=True)
        with c_meta:
            m1, m2 = st.columns(2)
            m1.metric(
                "LLM-Stated Confidence",
                percent(llm_conf),
                delta=f"Gap: {points(llm_conf - final_conf)}",
                delta_color="off",
            )
            m2.metric("Provider", value_label(trace.get("provider_used")))
            cand_label = case["applicant_name"] if case else trace["case_id"]
            st.caption(
                f"Candidate: {cand_label} ({trace['case_id']}) · "
                f"Job: {trace.get('job_id') or '—'} · "
                f"Decided: {format_datetime(trace.get('timestamp'))}"
            )
            st.caption(
                f"Conflicts: {len(trace.get('conflicts') or [])} · "
                f"Missing Info: {len(trace.get('missing_info') or [])} · "
                f"Capped Criteria: {len(trace.get('capped_criteria') or [])}"
            )
            b1, b2 = st.columns(2)
            with b1:
                if st.button("Open in Audit Trail", key="rec_new_open_audit", use_container_width=True):
                    st.session_state["audit_trace_select"] = trace["trace_id"]
                    navigate_to("Audit Trail")
                    st.rerun()
            with b2:
                if st.button("Open in Decision Review", key="rec_new_open_review", use_container_width=True):
                    st.session_state["decision_review_case_id"] = trace["case_id"]
                    navigate_to("Decision Review")
                    st.rerun()

        hr = trace.get("human_review") or {}
        if decision_str == "NOT_RECOMMENDED" or hr.get("status") == "pending_recruiter_confirmation":
            st.warning(
                "Pending Recruiter Confirmation: Non-recommended candidates require explicit "
                "recruiter confirmation or override in the Audit Trail."
            )

        st.markdown("#### Reasoning Path")
        steps = trace.get("reasoning_path") or []
        if steps:
            for step in steps:
                desc = clean_display_text(step.get("description") or step.get("claim") or "")
                st.markdown(f"- **Step {step.get('step', '?')}:** {desc}")
        else:
            st.caption("No reasoning steps recorded on this trace.")


def _naive_keyword_baseline(
    evidence: list[dict[str, Any]],
    job: dict[str, Any],
) -> tuple[int, str]:
    """Compute a naive keyword-overlap baseline score (Typical AI) without verification."""
    must_haves = [str(m).strip().lower() for m in (job.get("must_haves") or []) if m != "work_eligibility"]
    title_words = [w.lower() for w in str(job.get("title") or "").split() if len(w) > 2]
    target_tokens = list(dict.fromkeys([*must_haves, *title_words])) or ["c++"]

    resume_text = ""
    for item in evidence:
        if str(item.get("evidence_type") or item.get("source_name") or "").lower() == "resume":
            resume_text = json.dumps(item.get("content") or {}).lower()
            break

    hits = sum(1 for tok in target_tokens if tok in resume_text)
    pct = int(round((hits / len(target_tokens)) * 100)) if target_tokens else 50
    label = "Shortlist" if pct >= 50 else "Reject"
    return pct, label


def render_candidate_ranking(
    repo: NirnayRepository,
    pipeline: NirnayPipeline,
    navigate_to: Callable[[str], None],
) -> None:
    """Render Recruitment Page 3: Candidate Ranking & Typical AI vs Nirnay toggle."""
    _page_header(
        "Candidate Ranking",
        "Rank candidates per requisition with verification flags and baseline comparison.",
    )

    jobs = repo.list_jobs()
    if not jobs:
        st.warning("No job requisitions found.")
        return

    job_map = {str(j["job_id"]): j for j in jobs}
    c_job, c_btn, c_tog = st.columns([2.0, 1.3, 1.3], vertical_alignment="bottom")
    with c_job:
        selected_job_id = st.selectbox(
            "Select Job Requisition",
            options=list(job_map.keys()),
            format_func=lambda jid: f"{jid} — {job_map[jid]['title']}",
            key="rec_rank_job",
        )
    job = job_map[selected_job_id]
    job_cases = [c for c in repo.list_cases(domain="recruitment") if c.get("job_id") == selected_job_id]

    unscreened = [c["case_id"] for c in job_cases if repo.get_latest_trace_for_case(c["case_id"]) is None]
    with c_btn:
        if st.button(
            f"Screen All ({len(unscreened)} pending)" if unscreened else "Re-screen All",
            key="rec_rank_screen_all",
            use_container_width=True,
        ):
            targets = unscreened if unscreened else [c["case_id"] for c in job_cases]
            for cid in targets:
                pipeline.run_decision(cid)
            st.rerun()
    with c_tog:
        show_typical = st.toggle("Typical AI vs Nirnay", value=False, key="rec_typical_toggle")

    rows: list[dict[str, Any]] = []
    baseline_rows: list[dict[str, Any]] = []

    for c in job_cases:
        cid = str(c["case_id"])
        trace = repo.get_latest_trace_for_case(cid)
        evidence = repo.get_evidence_for_case(cid)
        base_pct, base_dec = _naive_keyword_baseline(evidence, job)

        if trace is None:
            rows.append(
                {
                    "candidate": f"{cid} — {c['applicant_name']}",
                    "match_num": -1,
                    "overall_match": "Not Screened",
                    "decision": "Not Screened",
                    "confidence": "—",
                    "flags": "Pending Screening",
                }
            )
            continue

        match_val = trace.get("overall_match")
        match_num = int(round(float(match_val))) if match_val is not None else 0
        conf = float((trace.get("uncertainty") or {}).get("final_confidence", 0.0))

        flags: list[str] = []
        if trace.get("conflicts"):
            flags.append("Conflict")
        if trace.get("missing_info"):
            flags.append("Missing Info")
        if trace.get("capped_criteria"):
            flags.append("Unverified")
        reviews = repo.get_human_reviews(trace_id=trace["trace_id"])
        hr = trace.get("human_review") or {}
        if any(r.get("action") == "overridden" for r in reviews) or hr.get("action") == "overridden":
            flags.append("Overridden")

        rows.append(
            {
                "candidate": f"{cid} — {c['applicant_name']}",
                "match_num": match_num,
                "overall_match": f"{match_num}%",
                "decision": value_label(trace.get("decision")),
                "confidence": percent(conf),
                "flags": ", ".join(flags) if flags else "None",
            }
        )
        baseline_rows.append(
            {
                "candidate": f"{cid} — {c['applicant_name']}",
                "baseline_match": f"{base_pct}%",
                "baseline_decision": base_dec,
                "nirnay_match": f"{match_num}%",
                "nirnay_decision": value_label(trace.get("decision")),
                "nirnay_flags": ", ".join(flags) if flags else "None",
            }
        )

    rows.sort(key=lambda r: r["match_num"], reverse=True)
    display_rows = [
        {k: v for k, v in r.items() if k != "match_num"}
        for r in rows
    ]

    with st.container(border=True):
        st.markdown(f"#### Ranked Candidates — {job['title']} ({selected_job_id})")
        if display_rows:
            st.dataframe(
                display_rows,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "candidate": st.column_config.TextColumn(column_label("candidate")),
                    "overall_match": st.column_config.TextColumn("Match"),
                    "decision": st.column_config.TextColumn(column_label("decision")),
                    "confidence": st.column_config.TextColumn(column_label("confidence")),
                    "flags": st.column_config.TextColumn(column_label("flags")),
                },
            )
        else:
            st.info("No candidates found for this job.")

    if show_typical:
        with st.container(border=True):
            st.markdown("#### Typical AI vs Nirnay Comparison")
            st.caption(
                "Typical resume-matching AI (baseline) relies on unverified keyword overlap "
                "without blind PII stripping, verification caps, or conflict gates."
            )
            if baseline_rows:
                st.dataframe(
                    baseline_rows,
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "candidate": st.column_config.TextColumn("Candidate"),
                        "baseline_match": st.column_config.TextColumn("Typical AI Overlap"),
                        "baseline_decision": st.column_config.TextColumn("Typical AI Call"),
                        "nirnay_match": st.column_config.TextColumn("Nirnay Match"),
                        "nirnay_decision": st.column_config.TextColumn("Nirnay Decision"),
                        "nirnay_flags": st.column_config.TextColumn("Nirnay Safeguards"),
                    },
                )
            else:
                st.info("Screen candidates first to compare Typical AI vs Nirnay.")


def render_recruitment_audit_trail(
    repo: NirnayRepository,
    pipeline: NirnayPipeline,
    graph_fig_fn: Callable[[dict[str, Any]], Any],
) -> None:
    """Render Recruitment Page 4: Candidate Scorecard, Blind Screening & Human Review."""
    _page_header(
        "Audit Trail",
        "Inspect criterion scorecard, evidence provenance, blind screening redactions, and human overrides.",
    )
    traces = _list_recruitment_traces(repo)
    if not traces:
        st.info("No recruitment traces available yet. Run a screening in New Screening.")
        return

    trace_ids = [str(t["trace_id"]) for t in traces]
    default_id = st.session_state.get("active_trace_id")
    fallback_id = default_id if default_id in trace_ids else trace_ids[0]
    if st.session_state.get("audit_trace_select") not in trace_ids:
        st.session_state["audit_trace_select"] = fallback_id

    with st.container(border=True):
        selected_id = st.selectbox(
            "Select Screening Trace",
            options=trace_ids,
            key="audit_trace_select",
        )
    trace = repo.get_decision_trace(selected_id)
    if not trace:
        st.warning("Selected trace not found.")
        return

    case = repo.get_case(trace["case_id"])
    job = repo.get_job(str(trace.get("job_id") or "")) if trace.get("job_id") else None
    rubric = (job or {}).get("rubric") or DEFAULT_RUBRIC_V1
    scores = trace.get("scores") or {}
    capped = set(trace.get("capped_criteria") or [])
    evidence = trace.get("evidence") or []
    present_ev_types = {
        str(ev.get("source_type") or ev.get("evidence_type") or ev.get("source_name") or "").lower()
        for ev in evidence
    }
    provider_label = value_label(trace.get("provider_used"))
    model_used = str(trace.get("model_used") or provider_label)
    scored_by_str = f"{provider_label} ({model_used})"

    with st.container(border=True):
        st.markdown("#### Candidate Scorecard")
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Candidate", f"{trace['case_id']} ({case['applicant_name']})" if case else trace["case_id"])
        m2.metric("Decision", value_label(trace.get("decision")))
        m3.metric(
            "Overall Match",
            f"{int(round(float(trace['overall_match'])))}%" if trace.get("overall_match") is not None else "—",
        )
        m4.metric("Rubric Version", str(trace.get("rubric_version") or "v1"))

        scorecard_rows = []
        for crit, weight in rubric.items():
            raw_val = scores.get(crit)
            score_str = f"{int(round(float(raw_val)))}/100" if raw_val is not None else "—"
            corroborating = [
                value_label(src)
                for src in _CRITERION_EVIDENCE_MAP.get(crit, ())
                if src in present_ev_types
            ]
            ev_str = ", ".join(corroborating) if corroborating else "Resume Only"
            verified_str = "Capped (Unverified)" if crit in capped else "Yes"
            scorecard_rows.append(
                {
                    "criterion": f"{crit} ({int(round(float(weight) * 100))}%)",
                    "score": score_str,
                    "evidence": ev_str,
                    "verified": verified_str,
                    "scored_by": scored_by_str,
                }
            )
        st.dataframe(
            scorecard_rows,
            use_container_width=True,
            hide_index=True,
            column_config={
                "criterion": st.column_config.TextColumn(column_label("criterion")),
                "score": st.column_config.TextColumn(column_label("score")),
                "evidence": st.column_config.TextColumn("Evidence"),
                "verified": st.column_config.TextColumn(column_label("verified")),
                "scored_by": st.column_config.TextColumn(column_label("scored_by")),
            },
        )

        docs = [value_label(d) for d in (trace.get("documents_evaluated") or [])]
        st.caption(
            f"Job: {trace.get('job_id') or '—'} · "
            f"Documents Evaluated: {', '.join(docs) if docs else 'None'}"
        )

    with st.container(border=True):
        st.markdown("#### Evidence Provenance")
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
                    "evidence_id": st.column_config.TextColumn(column_label("evidence_id")),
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
        st.plotly_chart(
            graph_fig_fn(trace.get("evidence_graph") or {}),
            use_container_width=True,
            config={"displayModeBar": False},
        )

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
            for ev_type, label in RECRUITMENT_REQUIRED_EVIDENCE_META:
                if ev_type in missing:
                    st.markdown(f"- ❌ **{label}** — *Missing*")
                else:
                    st.markdown(f"- ✅ {label}")

    with st.container(border=True):
        st.markdown("#### Policy Checks & Blind Screening")
        excluded_fields = [value_label(f) for f in (trace.get("excluded_fields") or [])]
        st.info(
            "Blind Screening Active — Protected fields stripped before LLM call: "
            + (", ".join(excluded_fields) if excluded_fields else "None detected in payload")
        )
        policy_checks = trace.get("policy_checks") or []
        if policy_checks:
            policy_rows = [
                {
                    "policy_id": str(p.get("policy_id") or "—"),
                    "name": value_label(p.get("name") or p.get("policy_id")),
                    "rule_type": value_label(p.get("kind") or p.get("rule_type") or "hard"),
                    "passed": "Passed" if p.get("passed") else "Failed",
                    "action_taken": value_label(p.get("action") or p.get("action_taken") or "PASS"),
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

    with st.container(border=True):
        st.markdown("#### Confidence Breakdown")
        u = trace.get("uncertainty") or {}
        ev_score = float(u.get("evidence_score", 0.0))
        c_pen = float(u.get("conflict_penalty", 0.0))
        m_pen = float(u.get("missing_penalty", 0.0))
        cal = float(u.get("calibration_factor", 1.0))
        final_c = float(u.get("final_confidence", 0.0))

        cb1, cb2, cb3, cb4, cb5 = st.columns(5)
        cb1.metric("Evidence Support", percent(ev_score))
        cb2.metric("Conflict Penalty", percent(c_pen))
        cb3.metric("Missing Info Penalty", percent(m_pen))
        cb4.metric("Calibration Factor", percent(cal))
        cb5.metric("Final Confidence", percent(final_c))

    with st.container(border=True):
        st.markdown("#### Human Review History & Confirm / Override")
        reviews = repo.get_human_reviews(trace_id=selected_id)
        if reviews:
            st.dataframe(
                [
                    {
                        "reviewer": str(r.get("reviewer") or "—"),
                        "action": value_label(r.get("action")),
                        "reason": clean_display_text(str(r.get("reason") or "—")),
                        "timestamp": format_datetime(r.get("timestamp")),
                    }
                    for r in reviews
                ],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "reviewer": st.column_config.TextColumn(column_label("reviewer")),
                    "action": st.column_config.TextColumn(column_label("action")),
                    "reason": st.column_config.TextColumn(column_label("reason")),
                    "timestamp": st.column_config.TextColumn(column_label("timestamp")),
                },
            )
        else:
            hr = trace.get("human_review") or {}
            status_val = hr.get("status")
            if status_val:
                st.info(f"Current Review Status: {value_label(status_val)}")
            else:
                st.caption("No human review events recorded for this trace yet.")

        with st.form("rec_human_review_form"):
            r_col1, r_col2 = st.columns(2)
            with r_col1:
                reviewer_name = st.text_input("Reviewer Name", value="Lead Recruiter")
            with r_col2:
                review_action = st.radio(
                    "Review Action",
                    options=["confirmed", "overridden"],
                    format_func=value_label,
                    horizontal=True,
                )
            review_reason = st.text_input(
                "Reason (Required)",
                placeholder="Explain why you are confirming or overriding this AI decision...",
            )
            submit_review = st.form_submit_button("Submit Human Review", type="primary")
            if submit_review:
                if not review_reason.strip():
                    st.error("Please provide a reason before submitting a human review.")
                else:
                    pipeline.record_human_review(
                        trace_id=selected_id,
                        reviewer=reviewer_name.strip() or "Lead Recruiter",
                        action=review_action,
                        reason=review_reason.strip(),
                    )
                    st.success(f"Recorded human review ({value_label(review_action)}).")
                    st.rerun()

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


def render_decision_review(
    repo: NirnayRepository,
    pipeline: NirnayPipeline,
) -> None:
    """Render Recruitment Page 5: Recruiter Audit View vs Candidate-Facing Summary."""
    _page_header(
        "Decision Review",
        "Compare the internal Recruiter Audit View with the PII-free Candidate-Facing Summary.",
    )

    cases = repo.list_cases(domain="recruitment")
    if not cases:
        st.info("No recruitment candidates found.")
        return

    case_ids = [str(c["case_id"]) for c in cases]
    case_map = {str(c["case_id"]): c for c in cases}
    preferred = st.session_state.get("decision_review_case_id")
    if preferred not in case_ids:
        preferred = "REC-C" if "REC-C" in case_ids else case_ids[0]
    if st.session_state.get("decision_review_select") not in case_ids:
        st.session_state["decision_review_select"] = preferred

    with st.container(border=True):
        c_sel, c_view = st.columns([1.6, 1.4], vertical_alignment="bottom")
        with c_sel:
            selected_cid = st.selectbox(
                "Select Candidate",
                options=case_ids,
                format_func=lambda cid: f"{cid} — {case_map[cid]['applicant_name']}",
                key="decision_review_select",
            )
        with c_view:
            view_mode = st.radio(
                "View Mode",
                options=["Recruiter Audit View", "Candidate-Facing Summary"],
                horizontal=True,
                key="decision_review_mode",
            )

    trace = repo.get_latest_trace_for_case(selected_cid)
    if trace is None:
        st.info(f"No screening trace yet for {selected_cid}.")
        if st.button("Run Screening Now", type="primary", key="rec_rev_run_now"):
            pipeline.run_decision(selected_cid)
            st.rerun()
        return

    human_reviews = repo.get_human_reviews(trace_id=trace["trace_id"])

    if view_mode == "Recruiter Audit View":
        with st.container(border=True):
            st.markdown("#### Recruiter Audit View (Internal)")
            dec = str(trace.get("decision") or "")
            conf = float((trace.get("uncertainty") or {}).get("final_confidence", 0.0))
            a1, a2, a3 = st.columns(3)
            a1.metric("Decision", value_label(dec))
            a2.metric(
                "Overall Match",
                f"{int(round(float(trace['overall_match'])))}%" if trace.get("overall_match") is not None else "—",
            )
            a3.metric("Calibrated Confidence", percent(conf))

            scores = trace.get("scores") or {}
            if scores:
                st.markdown("**Criterion Scores**")
                for crit, val in scores.items():
                    st.markdown(f"- **{crit}:** {int(round(float(val)))}/100")

            excluded = [value_label(f) for f in (trace.get("excluded_fields") or [])]
            st.caption("Excluded PII/Institution Fields: " + (", ".join(excluded) if excluded else "None"))

            conflicts = trace.get("conflicts") or []
            if conflicts:
                for c in conflicts:
                    st.warning(clean_display_text(c.get("description") or str(c)))
            else:
                st.success("No cross-source conflicts.")
    else:
        summary = build_candidate_summary(trace, human_reviews)
        html_doc = render_candidate_summary_html(summary)

        with st.container(border=True):
            st.markdown("#### Candidate-Facing Summary (PII-Free)")
            s1, s2, s3 = st.columns(3)
            s1.metric("Status", str(summary.get("decision") or "—"))
            s2.metric(
                "Overall Match",
                f"{summary['overall_match']}%" if summary.get("overall_match") is not None else "—",
            )
            s3.metric("Human Review", value_label(summary.get("human_review_status")))

            st.markdown("**Criteria Evaluated**")
            st.dataframe(
                [
                    {
                        "criterion": str(c.get("criterion") or "—"),
                        "weight": f"{int(round(float(c.get('weight', 0)) * 100))}%",
                        "score": f"{int(round(float(c['score'])))}/100" if c.get("score") is not None else "—",
                    }
                    for c in summary.get("criteria_used") or []
                ],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "criterion": st.column_config.TextColumn(column_label("criterion")),
                    "weight": st.column_config.TextColumn("Weight"),
                    "score": st.column_config.TextColumn(column_label("score")),
                },
            )

            col_s, col_g = st.columns(2)
            with col_s:
                st.markdown("**Strengths**")
                for item in summary.get("strengths") or ["None noted."]:
                    st.markdown(f"- {clean_display_text(item)}")
            with col_g:
                st.markdown("**Areas to Strengthen**")
                for item in summary.get("gaps") or ["No major gaps noted."]:
                    st.markdown(f"- {clean_display_text(item)}")

            st.markdown("**Missing or Unverified Information**")
            for item in summary.get("missing_or_unverified") or ["All required items verified."]:
                st.markdown(f"- {clean_display_text(item)}")

            st.markdown("**What Could Change This Outcome**")
            changes = summary.get("what_could_change_outcome") or []
            if changes:
                for ch in changes:
                    gain_pct = int(round(float(ch.get("estimated_confidence_gain", 0)) * 100))
                    st.markdown(f"- {clean_display_text(ch.get('action'))} (+{gain_pct}% confidence)")
            else:
                st.markdown("- No further actions needed.")

            dl1, dl2 = st.columns(2)
            with dl1:
                st.download_button(
                    "Download Candidate Summary (HTML)",
                    data=html_doc,
                    file_name=f"{selected_cid}_candidate_summary.html",
                    mime="text/html",
                    use_container_width=True,
                )
            with dl2:
                st.download_button(
                    "Download Candidate Summary (JSON)",
                    data=json.dumps(summary, indent=2),
                    file_name=f"{selected_cid}_candidate_summary.json",
                    mime="application/json",
                    use_container_width=True,
                )
