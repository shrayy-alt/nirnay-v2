"""End-to-end tests for NirnayPipeline orchestrator."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.seed_db import seed_database
from src.config import Settings
from src.db.repository import NirnayRepository
from src.engine.pipeline import NirnayPipeline
from src.llm.mock_provider import MockProvider
from src.llm.router import LLMRouter


def _build_pipeline(tmp_path: Path, name: str = "pipeline.db") -> tuple[NirnayRepository, NirnayPipeline]:
    db_path = tmp_path / name
    seed_database(str(db_path))
    repo = NirnayRepository(str(db_path))
    settings = Settings(db_path=str(db_path))
    router = LLMRouter(providers=[MockProvider(settings)], settings=settings)
    pipeline = NirnayPipeline(repo=repo, router=router, settings=settings)
    return repo, pipeline


def test_pipeline_cases_a_through_d(tmp_path: Path) -> None:
    repo, pipeline = _build_pipeline(tmp_path, "cases_ad.db")

    trace_a = pipeline.run_decision("CASE-A")
    assert trace_a["case_id"] == "CASE-A"
    assert trace_a["decision"] == "APPROVE"
    assert trace_a["uncertainty"]["final_confidence"] >= 0.75
    assert repo.get_decision_trace(trace_a["trace_id"]) is not None

    trace_b = pipeline.run_decision("CASE-B")
    assert trace_b["case_id"] == "CASE-B"
    assert trace_b["decision"] == "ESCALATE_TO_HUMAN"
    assert any(c.get("field") == "annual_income" for c in trace_b["conflicts"])

    trace_c = pipeline.run_decision("CASE-C")
    assert trace_c["case_id"] == "CASE-C"
    assert trace_c["decision"] == "ESCALATE_TO_HUMAN"
    assert "income_proof" in trace_c["missing_info"]

    trace_d = pipeline.run_decision("CASE-D")
    assert trace_d["case_id"] == "CASE-D"
    assert trace_d["decision"] == "REJECT"
    assert any(
        "fraud" in str(p.get("name", "")).lower()
        and p.get("rule_type") == "hard"
        and not p.get("passed")
        and p.get("action_taken") == "REJECT"
        for p in trace_d["policy_checks"]
    )


def test_pipeline_case_e_outcome_learning_and_duplicate_guard(tmp_path: Path) -> None:
    repo, pipeline = _build_pipeline(tmp_path, "case_e.db")

    pending = repo.list_pending_decisions()
    case_e_traces = [t for t in pending if t["case_id"] == "CASE-E"]
    assert len(case_e_traces) == 1
    trace_id = case_e_traces[0]["trace_id"]

    before_sources = repo.get_sources()
    result = pipeline.record_outcome(trace_id, "defaulted")

    assert result["trace"]["trace_id"] == trace_id
    assert result["trace"]["actual_outcome"] == "defaulted"
    assert result["trace"]["error_attribution"] is not None
    assert result["trace"]["error_attribution"]["category"] == "overconfidence"
    assert isinstance(result["before_brier"], float)
    assert isinstance(result["after_brier"], float)
    assert len(result["source_updates"]) > 0

    after_sources = repo.get_sources()
    first_update = result["source_updates"][0]
    src_name = first_update["source_name"]
    assert after_sources[src_name]["alpha"] == first_update["alpha"]
    assert after_sources[src_name]["beta"] == first_update["beta"]
    assert (
        after_sources[src_name]["alpha"] != before_sources[src_name]["alpha"]
        or after_sources[src_name]["beta"] != before_sources[src_name]["beta"]
    )

    with pytest.raises(ValueError, match="already"):
        pipeline.record_outcome(trace_id, "defaulted")


def test_pipeline_simulate_pending_outcomes(tmp_path: Path) -> None:
    repo, pipeline = _build_pipeline(tmp_path, "simulate.db")

    # Add a custom case with no seeded_outcome (should default to "repaid")
    custom_case_id = repo.create_custom_case(
        applicant={
            "applicant_name": "Neha Kapoor",
            "requested_amount": 500000,
            "currency": "INR",
            "purpose": "Personal Loan",
        },
        evidence_items=[
            {
                "source_name": "application_form",
                "evidence_type": "stated_income",
                "content": {"annual_income": 1200000},
            },
            {
                "source_name": "credit_bureau",
                "evidence_type": "credit_score",
                "content": {"score": 780, "dti": 0.22},
            },
            {
                "source_name": "bank_statements",
                "evidence_type": "bank_inflows",
                "content": {"annual_inflow": 1180000},
            },
            {
                "source_name": "employment_registry",
                "evidence_type": "employment_status",
                "content": {"status": "employed", "tenure_months": 48},
            },
            {
                "source_name": "fraud_watchlist",
                "evidence_type": "fraud_check",
                "content": {"flagged": False, "watchlist_hits": 0},
            },
            {
                "source_name": "income_proof",
                "evidence_type": "income_proof",
                "content": {"itr_verified_income": 1190000},
            },
        ],
    )
    custom_trace = pipeline.run_decision(custom_case_id)
    assert custom_trace["actual_outcome"] is None

    results = pipeline.simulate_pending_outcomes()
    assert len(results) >= 2
    assert repo.list_pending_decisions() == []

    by_case = {r["trace"]["case_id"]: r["trace"] for r in results}
    assert by_case["CASE-E"]["actual_outcome"] == "defaulted"
    assert by_case[custom_case_id]["actual_outcome"] == "repaid"
