from __future__ import annotations

import plotly.graph_objects as go


def test_sparkline_svg_multi_point_and_edge_cases():
    from ui.components import sparkline_svg

    svg = sparkline_svg([0.62, 0.71, 0.68, 0.82, 0.78], color="#F58A07", width=220, height=44)
    assert "<svg" in svg
    assert "</svg>" in svg
    assert "#F58A07" in svg
    assert "<path" in svg

    empty_svg = sparkline_svg([])
    assert "<svg" in empty_svg
    assert "</svg>" in empty_svg

    single_svg = sparkline_svg([0.75])
    assert "<svg" in single_svg
    assert "</svg>" in single_svg

    flat_svg = sparkline_svg([0.5, 0.5, 0.5])
    assert "<svg" in flat_svg
    assert "</svg>" in flat_svg


def test_badge_tones_and_escaping():
    from ui.components import badge

    green = badge("Approve", tone="green")
    assert "#DCFCE7" in green and "#16A34A" in green and "Approve" in green

    red = badge("Reject", tone="red")
    assert "#FEE2E2" in red and "#EF4444" in red and "Reject" in red

    amber = badge("Escalate to Human", tone="amber")
    assert "#FEF3C7" in amber and "#F59E0B" in amber and "Escalate to Human" in amber

    neutral = badge("Pending", tone="neutral")
    assert "#F3F4F6" in neutral and "#6B7280" in neutral and "Pending" in neutral

    fallback = badge("<script>", tone="unknown")
    assert "#F3F4F6" in fallback and "#6B7280" in fallback
    assert "<script>" not in fallback
    assert "&lt;script&gt;" in fallback


def test_kpi_card_renders_content_progress_delta_and_tooltip():
    from ui.components import kpi_card

    html = kpi_card(
        title="Decisions Audited",
        value="42",
        subtitle="31 Auto · 11 Escalated",
        delta_text="+4 pts",
        delta_tone="green",
        progress_ratio=0.74,
        progress_caption="74% Auto-Resolved",
        tooltip="Total audited decisions in database",
        icon="📊",
    )
    assert "tc-card" in html
    assert "Decisions Audited" in html
    assert "42" in html
    assert "31 Auto · 11 Escalated" in html
    assert "+4 pts" in html
    assert "74%" in html
    assert "74% Auto-Resolved" in html
    assert 'title="Total audited decisions in database"' in html
    assert "📊" in html

    minimal = kpi_card(title="Prediction Accuracy", value="81%")
    assert "tc-card" in minimal
    assert "81%" in minimal


def test_dark_card_renders_sparkline_delta_and_tooltip():
    from ui.components import dark_card

    html = dark_card(
        title="Average Confidence",
        value="78%",
        subtitle="Calibrated across 42 cases",
        delta_text="+3 pts",
        delta_tone="green",
        spark_values=[0.71, 0.74, 0.76, 0.78],
        tooltip="Mean calibrated confidence",
        icon="🛡️",
    )
    assert "tc-dark-card" in html
    assert "Average Confidence" in html
    assert "78%" in html
    assert "+3 pts" in html
    assert "<svg" in html
    assert "#F58A07" in html
    assert 'title="Mean calibrated confidence"' in html
    assert "🛡️" in html

    empty_spark = dark_card(title="Average Confidence", value="—", spark_values=[])
    assert "tc-dark-card" in empty_spark
    assert "<svg" in empty_spark


def test_checklist_renders_chip_progress_and_all_step_statuses():
    from ui.components import checklist

    steps = [
        {"label": "Evidence Identified", "status": "done"},
        {"label": "Provenance Tracked", "status": "done"},
        {"label": "Conflicts Checked", "status": "current"},
        {"label": "Missing Info Checked", "status": "pending"},
        {"label": "Policy Checked", "status": "pending"},
        {"label": "Confidence Scored", "status": "pending"},
        {"label": "Decision Traced", "status": "pending"},
        {"label": "Outcome Recorded", "status": "pending"},
    ]
    html = checklist("Audit Checklist · CASE-E", steps=steps, completed_count=2, total_count=8)
    assert "tc-card" in html
    assert "Audit Checklist · CASE-E" in html
    assert "2 of 8 Done" in html
    assert "25%" in html
    assert "Evidence Identified" in html
    assert "Conflicts Checked" in html
    assert "Outcome Recorded" in html
    assert "#16A34A" in html
    assert "#F58A07" in html
    assert "#D1D5DB" in html

    empty_html = checklist("Audit Checklist", steps=[], completed_count=0, total_count=0)
    assert "0 of 0 Done" in empty_html


def test_donut_with_errors_and_zero_errors():
    from ui.components import donut

    fig = donut(
        total_errors=10,
        top_categories=[
            {"category": "ignored_conflict", "label": "Ignored Conflict", "count": 5},
            {"category": "overconfidence", "label": "Overconfidence", "count": 3},
            {"category": "missing_information", "label": "Missing Information", "count": 2},
        ],
    )
    assert isinstance(fig, go.Figure)
    assert fig.data[0].hole == 0.68
    assert fig.layout.paper_bgcolor == "rgba(0,0,0,0)"
    assert fig.layout.plot_bgcolor == "rgba(0,0,0,0)"
    assert list(fig.data[0].marker.colors) == ["#111827", "#F58A07", "#D1D5DB"]
    ann_text = " ".join(a.text for a in fig.layout.annotations)
    assert "10" in ann_text
    assert "Errors" in ann_text

    zero_fig = donut(total_errors=0, top_categories=[])
    assert isinstance(zero_fig, go.Figure)
    assert zero_fig.data[0].hole == 0.68
    zero_ann_text = " ".join(a.text for a in zero_fig.layout.annotations)
    assert "0" in zero_ann_text
    assert "Errors" in zero_ann_text


def test_evidence_sources_card_renders_whole_percentages_and_empty_state():
    from ui.components import evidence_sources_card

    html = evidence_sources_card(
        [
            {"source_name": "credit_bureau", "label": "Credit Bureau", "reliability": 0.912},
            {"source_name": "applicant_stated", "label": "Applicant Stated", "reliability": 0.456},
        ]
    )
    assert "tc-dark-card" in html
    assert "Credit Bureau" in html
    assert "91%" in html
    assert "Applicant Stated" in html
    assert "46%" in html
    assert "0.912" not in html

    empty_html = evidence_sources_card([])
    assert "tc-dark-card" in empty_html


def test_list_row_renders_decision_badge_and_metadata():
    from ui.components import list_row

    approve_row = list_row(
        case_id="CASE-A",
        applicant_name="Aarav Mehta",
        decision="APPROVE",
        decision_label="Approve",
        confidence_pct="88%",
        relative_time_str="5 min ago",
    )
    assert "CASE-A" in approve_row
    assert "Aarav Mehta" in approve_row
    assert "Approve" in approve_row
    assert "#DCFCE7" in approve_row
    assert "88%" in approve_row
    assert "5 min ago" in approve_row

    reject_row = list_row(
        case_id="CASE-B",
        applicant_name="Riya Sen",
        decision="REJECT",
        decision_label="Reject",
        confidence_pct="79%",
        relative_time_str="1 hr ago",
    )
    assert "#FEE2E2" in reject_row


def test_confidence_ring_renders_svg_and_clamped_percentage():
    from ui.components import confidence_ring

    svg = confidence_ring(0.824, label="Calibrated Confidence")
    assert "<svg" in svg
    assert "</svg>" in svg
    assert "82%" in svg
    assert "Calibrated Confidence" in svg

    clamped = confidence_ring(1.5)
    assert "100%" in clamped

    zero = confidence_ring(-0.2)
    assert "0%" in zero
