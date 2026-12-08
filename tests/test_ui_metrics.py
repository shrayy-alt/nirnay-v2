"""Tests for read-only dashboard metrics aggregator (ui/metrics.py)."""

from __future__ import annotations

from pathlib import Path

from scripts.seed_db import seed_database
from src.db.repository import NirnayRepository
from src.engine.attribution import attribute_error
from ui.metrics import load_dashboard_metrics


EXPECTED_CHECKLIST_LABELS = [
    "Evidence Identified",
    "Provenance Tracked",
    "Conflicts Checked",
    "Missing Info Checked",
    "Policy Checked",
    "Confidence Scored",
    "Decision Traced",
    "Outcome Recorded",
]


def test_empty_db_safety(tmp_path: Path) -> None:
    db_path = tmp_path / "empty.db"
    repo = NirnayRepository(str(db_path))
    repo.init_schema()

    metrics = load_dashboard_metrics(repo)

    kpis = metrics["kpis"]
    assert kpis["average_confidence"] == 0.0
    assert kpis["confidence_delta"] == 0.0
    assert kpis["sparkline_points"] == []
    assert kpis["decisions_audited"] == 0
    assert kpis["auto_resolved_share"] == 0.0
    assert kpis["escalated_share"] == 0.0
    assert kpis["auto_resolved_count"] == 0
    assert kpis["escalated_count"] == 0
    assert kpis["prediction_accuracy"] == 0.0
    assert kpis["accuracy_delta"] == 0.0
    assert kpis["calibration_error"] == 0.0
    assert kpis["calibration_error_before"] == 0.0
    assert "%" in kpis["calibration_error_note"]

    cvr = metrics["confidence_vs_reality"]
    assert cvr["window"] == "All"
    assert cvr["batches"] == []

    checklist = metrics["audit_checklist"]
    assert checklist["completed_count"] == 0
    assert checklist["total_count"] == 8
    assert [s["label"] for s in checklist["steps"]] == EXPECTED_CHECKLIST_LABELS
    assert all(s["status"] == "pending" for s in checklist["steps"])

    donut = metrics["error_attribution_donut"]
    assert donut["total_errors"] == 0
    assert donut["top_categories"] == []

    assert metrics["evidence_sources"] == []
    assert metrics["recent_decisions"] == []


def test_seeded_db_metrics_and_window_slicing(tmp_path: Path) -> None:
    db_path = tmp_path / "seeded.db"
    seed_database(str(db_path))
    repo = NirnayRepository(str(db_path))

    metrics_all = load_dashboard_metrics(repo, window="All")
    metrics_50 = load_dashboard_metrics(repo, window="Last 50")
    metrics_100 = load_dashboard_metrics(repo, window="Last 100")

    kpis = metrics_all["kpis"]
    assert kpis["decisions_audited"] >= 200
    assert 0.0 < kpis["average_confidence"] <= 1.0
    assert 0.0 < kpis["prediction_accuracy"] <= 1.0
    assert 0.0 <= kpis["calibration_error"] <= 1.0
    assert 1 <= len(kpis["sparkline_points"]) <= 12
    assert kpis["auto_resolved_count"] + kpis["escalated_count"] == kpis["decisions_audited"]
    assert abs((kpis["auto_resolved_share"] + kpis["escalated_share"]) - 1.0) < 1e-6
    assert "→" in kpis["calibration_error_note"]

    # Window slicing on resolved decisions
    batches_all = metrics_all["confidence_vs_reality"]["batches"]
    batches_100 = metrics_100["confidence_vs_reality"]["batches"]
    batches_50 = metrics_50["confidence_vs_reality"]["batches"]

    assert metrics_all["confidence_vs_reality"]["window"] == "All"
    assert metrics_100["confidence_vs_reality"]["window"] == "Last 100"
    assert metrics_50["confidence_vs_reality"]["window"] == "Last 50"

    assert 1 <= len(batches_all) <= 7
    assert 1 <= len(batches_100) <= 7
    assert 1 <= len(batches_50) <= 7

    assert sum(b["count"] for b in batches_50) == 50
    assert sum(b["count"] for b in batches_100) == 100
    assert sum(b["count"] for b in batches_all) >= 200

    for b in batches_50:
        assert "batch_label" in b
        assert 0.0 <= b["predicted_confidence"] <= 1.0
        assert 0.0 <= b["actual_accuracy"] <= 1.0
        assert b["count"] > 0

    # Top-3 error attribution donut shares
    donut = metrics_all["error_attribution_donut"]
    assert donut["total_errors"] > 0
    top_cats = donut["top_categories"]
    assert 1 <= len(top_cats) <= 3
    for item in top_cats:
        assert item["count"] > 0
        assert 0.0 < item["share"] <= 1.0
        assert item["label"]
    assert sum(item["share"] for item in top_cats) <= 1.000001

    # Evidence sources
    assert len(metrics_all["evidence_sources"]) == 6
    for src in metrics_all["evidence_sources"]:
        assert 0.0 <= src["reliability"] <= 1.0
        assert src["alpha"] > 0
        assert src["beta"] > 0


def test_case_e_pending_vs_resolved_checklist(tmp_path: Path) -> None:
    db_path = tmp_path / "case_e.db"
    seed_database(str(db_path))
    repo = NirnayRepository(str(db_path))

    pending_metrics = load_dashboard_metrics(repo, selected_case_id="CASE-E")
    checklist = pending_metrics["audit_checklist"]
    assert checklist["case_id"] == "CASE-E"
    assert checklist["completed_count"] == 7
    assert checklist["total_count"] == 8
    assert [s["label"] for s in checklist["steps"]] == EXPECTED_CHECKLIST_LABELS
    assert [s["status"] for s in checklist["steps"][:7]] == ["done"] * 7
    assert checklist["steps"][7]["label"] == "Outcome Recorded"
    assert checklist["steps"][7]["status"] == "current"

    # Now resolve CASE-E in the DB and verify 8/8 done
    trace = repo.get_latest_trace_for_case("CASE-E")
    assert trace is not None
    attr = attribute_error(trace, "defaulted")
    repo.update_decision_outcome(trace["trace_id"], "defaulted", attr)

    resolved_metrics = load_dashboard_metrics(repo, selected_case_id="CASE-E")
    resolved_checklist = resolved_metrics["audit_checklist"]
    assert resolved_checklist["completed_count"] == 8
    assert resolved_checklist["total_count"] == 8
    assert all(s["status"] == "done" for s in resolved_checklist["steps"])


def test_recent_decisions_search_filtering(tmp_path: Path) -> None:
    db_path = tmp_path / "search.db"
    seed_database(str(db_path))
    repo = NirnayRepository(str(db_path))

    unfiltered = load_dashboard_metrics(repo)
    assert 1 <= len(unfiltered["recent_decisions"]) <= 6

    case_e = repo.get_case("CASE-E")
    assert case_e is not None
    name_fragment = case_e["applicant_name"].split()[0].lower()

    by_case_id = load_dashboard_metrics(repo, search_query="case-e")
    assert len(by_case_id["recent_decisions"]) >= 1
    assert all("CASE-E" in row["case_id"].upper() for row in by_case_id["recent_decisions"])

    by_name = load_dashboard_metrics(repo, search_query=name_fragment)
    assert len(by_name["recent_decisions"]) >= 1
    assert any(row["case_id"] == "CASE-E" for row in by_name["recent_decisions"])

    no_match = load_dashboard_metrics(repo, search_query="__nonexistent_applicant_xyz__")
    assert no_match["recent_decisions"] == []


def test_recruitment_domain_metrics_and_override_rate(tmp_path: Path) -> None:
    db_path = tmp_path / "rec_metrics.db"
    seed_database(str(db_path))
    repo = NirnayRepository(str(db_path))

    rec_metrics = load_dashboard_metrics(repo, window="All", domain="recruitment")
    kpis = rec_metrics["kpis"]

    assert kpis["decisions_audited"] >= 120
    assert 0.0 < kpis["average_confidence"] <= 1.0
    assert 0.0 < kpis["prediction_accuracy"] <= 1.0
    assert 0.0 <= kpis["override_rate"] <= 1.0
    assert kpis["override_count"] >= 1
    assert kpis["auto_resolved_count"] + kpis["escalated_count"] == kpis["decisions_audited"]

    # Recruitment evidence sources (7 sources)
    assert len(rec_metrics["evidence_sources"]) == 7
    rec_source_names = {s["source_name"] for s in rec_metrics["evidence_sources"]}
    assert "coding_test" in rec_source_names
    assert "resume" in rec_source_names

    # Recent decisions include job_id and overall_match
    assert len(rec_metrics["recent_decisions"]) >= 1
    first = rec_metrics["recent_decisions"][0]
    assert "job_id" in first
    assert "overall_match" in first

    # Record an override on REC-G's seeded trace and verify override_count increases
    before_overrides = kpis["override_count"]
    from src.engine.pipeline import NirnayPipeline
    from src.config import load_settings

    pipeline = NirnayPipeline(repo=repo, settings=load_settings())
    trace_g = repo.get_latest_trace_for_case("REC-G")
    assert trace_g is not None
    pipeline.record_human_review(
        trace_id=trace_g["trace_id"],
        reviewer="Lead Recruiter",
        action="overridden",
        reason="Candidate failed cultural & system design follow-up.",
    )

    after_metrics = load_dashboard_metrics(repo, window="All", domain="recruitment")
    assert after_metrics["kpis"]["override_count"] == before_overrides + 1
    assert after_metrics["kpis"]["override_rate"] > kpis["override_rate"]
