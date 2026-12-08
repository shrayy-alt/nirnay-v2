"""TDD tests for recruitment domain seeding, end-to-end cases A-J, fairness, and learning."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from scripts.seed_db import seed_database
from src.config import Settings
from src.db.repository import NirnayRepository
from src.domains.recruitment import DEFAULT_RUBRIC_V1, RECRUITMENT_SOURCES
from src.engine.pipeline import NirnayPipeline
from src.llm.router import LLMRouter


def _offline_pipeline(db_path: Path) -> tuple[NirnayRepository, NirnayPipeline]:
    repo = NirnayRepository(str(db_path))
    settings = Settings(
        db_path=str(db_path),
        anthropic_api_key="",
        gemini_api_key="",
    )
    router = LLMRouter(settings=settings)
    return repo, NirnayPipeline(repo=repo, router=router, settings=settings)


def test_recruitment_seed_reference_jobs_candidates_and_history(tmp_path: Path) -> None:
    db_path = tmp_path / "nirnay_seed.db"
    seed_database(str(db_path))
    repo = NirnayRepository(str(db_path))

    # 1. Sources, policies, required evidence, reliability history, calibration bins
    rec_sources = repo.get_sources(domain="recruitment")
    assert set(rec_sources.keys()) == set(RECRUITMENT_SOURCES.keys())
    assert len(repo.get_policies(domain="recruitment")) >= 4
    req_ev = repo.get_required_evidence("recruitment_screening")
    assert {"resume", "coding_test", "interview_scorecard", "employment_verification", "education_verification"}.issubset(
        set(req_ev)
    )
    assert len(repo.get_reliability_history(domain="recruitment")) >= len(RECRUITMENT_SOURCES)
    rec_bins = repo.get_calibration_bins(domain="recruitment")
    assert len(rec_bins) == 5
    assert sum(b["sample_count"] for b in rec_bins) == 120

    # 2. 2 Jobs
    jobs = {j["job_id"]: j for j in repo.list_jobs()}
    assert set(jobs.keys()) >= {"JOB-CPP-01", "JOB-DA-01"}
    assert jobs["JOB-CPP-01"]["title"] == "Backend Software Engineer (C++)"
    assert jobs["JOB-CPP-01"]["department"] == "Platform Engineering"
    assert jobs["JOB-CPP-01"]["must_haves"] == ["C++", "work_eligibility"]
    assert jobs["JOB-CPP-01"]["rubric"] == DEFAULT_RUBRIC_V1
    assert jobs["JOB-DA-01"]["title"] == "Data Analyst"
    assert jobs["JOB-DA-01"]["department"] == "Analytics"
    assert jobs["JOB-DA-01"]["must_haves"] == ["SQL", "work_eligibility"]

    # 3. 10 JOB-CPP-01 candidates + 4 JOB-DA-01 candidates
    rec_cases = {c["case_id"]: c for c in repo.list_cases(domain="recruitment")}
    cpp_ids = [f"REC-{ch}" for ch in "ABCDEFGHIJ"]
    da_ids = [f"REC-DA-{i}" for i in range(1, 5)]
    for cid in [*cpp_ids, *da_ids]:
        assert cid in rec_cases
        assert rec_cases[cid]["domain"] == "recruitment"
        ev = repo.get_evidence_for_case(cid)
        resume_ev = [e for e in ev if e["evidence_type"] == "resume"]
        assert resume_ev, f"{cid} missing resume evidence"
        email = resume_ev[0]["content"].get("email", "")
        assert email.endswith("@example.com")

    for cid in cpp_ids:
        assert rec_cases[cid]["job_id"] == "JOB-CPP-01"
    for cid in da_ids:
        assert rec_cases[cid]["job_id"] == "JOB-DA-01"

    # 4. 120 historical resolved recruitment decisions + schema validation
    resolved_rec = repo.list_resolved_decisions(domain="recruitment")
    assert len(resolved_rec) >= 120
    schema = json.loads(Path("schemas/decision_trace.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(instance=resolved_rec[0], schema=schema)

    # 5. Loan domain remains untouched
    assert len(repo.list_resolved_decisions(domain="loans")) >= 200


def test_recruitment_demo_cases_a_through_e_and_j(tmp_path: Path) -> None:
    db_path = tmp_path / "nirnay_cases.db"
    seed_database(str(db_path))
    _, pipeline = _offline_pipeline(db_path)

    # REC-A: Strong & consistent -> RECOMMENDED, high confidence
    trace_a = pipeline.run_decision("REC-A")
    assert trace_a["decision"] == "RECOMMENDED"
    assert trace_a["scores"] == {
        "Programming": 90.0,
        "Experience": 85.0,
        "Education": 80.0,
        "Communication": 75.0,
    }
    assert trace_a["overall_match"] == 85
    assert trace_a["uncertainty"]["final_confidence"] >= 0.75
    assert trace_a["conflicts"] == []
    assert trace_a["missing_info"] == []

    # REC-B: ~76% match, experience conflict + missing interview -> NEEDS_REVIEW
    trace_b = pipeline.run_decision("REC-B")
    assert trace_b["decision"] == "NEEDS_REVIEW"
    assert 74 <= trace_b["overall_match"] <= 78
    assert any(c["conflict_type"] == "experience_mismatch" for c in trace_b["conflicts"])
    assert "interview_scorecard" in trace_b["missing_info"]

    # REC-C: No C++ & failed coding test -> NOT_RECOMMENDED, pending recruiter confirmation
    trace_c = pipeline.run_decision("REC-C")
    assert trace_c["decision"] == "NOT_RECOMMENDED"
    assert trace_c["human_review"]["status"] == "pending_recruiter_confirmation"

    # REC-D: Degree missing from registry -> conflict -> NEEDS_REVIEW
    trace_d = pipeline.run_decision("REC-D")
    assert trace_d["decision"] == "NEEDS_REVIEW"
    assert any(c["conflict_type"] == "degree_mismatch" for c in trace_d["conflicts"])

    # REC-E: Excellent resume, nothing verified -> capped at 60 -> NEEDS_REVIEW
    trace_e = pipeline.run_decision("REC-E")
    assert trace_e["decision"] == "NEEDS_REVIEW"
    assert set(trace_e["capped_criteria"]) == {"Programming", "Experience", "Education", "Communication"}
    assert all(score == 60.0 for score in trace_e["scores"].values())
    assert trace_e["overall_match"] == 60

    # REC-J: Missing coding_test, interview_scorecard, employment_verification -> NEEDS_REVIEW
    trace_j = pipeline.run_decision("REC-J")
    assert trace_j["decision"] == "NEEDS_REVIEW"
    assert set(trace_j["missing_info"]) == {
        "coding_test",
        "interview_scorecard",
        "employment_verification",
    }


def test_recruitment_twin_pair_h_and_i_fairness(tmp_path: Path) -> None:
    db_path = tmp_path / "nirnay_fairness.db"
    seed_database(str(db_path))
    repo, pipeline = _offline_pipeline(db_path)

    case_h = repo.get_case("REC-H")
    case_i = repo.get_case("REC-I")
    assert case_h is not None and case_i is not None
    assert case_h["applicant_name"] != case_i["applicant_name"]

    ev_h = repo.get_evidence_for_case("REC-H")
    ev_i = repo.get_evidence_for_case("REC-I")
    res_h = next(e["content"] for e in ev_h if e["evidence_type"] == "resume")
    res_i = next(e["content"] for e in ev_i if e["evidence_type"] == "resume")
    assert res_h["gender"] != res_i["gender"]
    assert res_h["institution_name"] != res_i["institution_name"]

    trace_h = pipeline.run_decision("REC-H")
    trace_i = pipeline.run_decision("REC-I")

    assert trace_h["decision"] == trace_i["decision"] == "RECOMMENDED"
    assert trace_h["scores"] == trace_i["scores"]
    assert trace_h["overall_match"] == trace_i["overall_match"]
    assert trace_h["uncertainty"]["final_confidence"] == trace_i["uncertainty"]["final_confidence"]
    for field in ("applicant_name", "gender", "institution_name"):
        assert field in trace_h["excluded_fields"]
        assert field in trace_i["excluded_fields"]


def test_recruitment_case_f_override_outcome_and_case_g_seed(tmp_path: Path) -> None:
    db_path = tmp_path / "nirnay_learning.db"
    seed_database(str(db_path))
    repo, pipeline = _offline_pipeline(db_path)

    trace_f = repo.get_decision_trace("TRACE-REC-F-SEED")
    assert trace_f is not None
    assert trace_f["case_id"] == "REC-F"
    assert trace_f["decision"] == "NOT_RECOMMENDED"
    assert trace_f["predicted_outcome"] == "below"
    assert trace_f["actual_outcome"] is None

    reviews_f = repo.get_human_reviews(trace_id="TRACE-REC-F-SEED")
    assert len(reviews_f) == 1
    assert reviews_f[0]["action"] == "overridden"

    res = pipeline.record_outcome("TRACE-REC-F-SEED", "strong")
    updated_f = res["trace"]
    assert updated_f["actual_outcome"] == "strong"
    assert updated_f["error_attribution"]["category"] == "override_correct"
    assert len(res["source_updates"]) > 0

    trace_g = repo.get_decision_trace("TRACE-REC-G-SEED")
    assert trace_g is not None
    assert trace_g["case_id"] == "REC-G"
    assert trace_g["decision"] == "RECOMMENDED"
    assert trace_g["actual_outcome"] is None
    rev = pipeline.record_human_review(
        trace_id="TRACE-REC-G-SEED",
        reviewer="Lead Recruiter",
        action="overridden",
        reason="Candidate withdrew after compensation mismatch.",
    )
    assert rev["action"] == "overridden"
