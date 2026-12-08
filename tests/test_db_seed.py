import json
from pathlib import Path

import jsonschema
import pytest

from scripts.seed_db import seed_database
from src.db.repository import NirnayRepository


def test_seed_creates_demo_cases_and_history(tmp_path: Path):
    db_path = tmp_path / "test.db"
    seed_database(str(db_path))

    repo = NirnayRepository(str(db_path))

    # Demo cases CASE-A through CASE-E exist with INR amounts
    cases = repo.list_cases()
    case_map = {c["case_id"]: c for c in cases}
    for cid in ("CASE-A", "CASE-B", "CASE-C", "CASE-D", "CASE-E"):
        assert cid in case_map
        assert case_map[cid]["currency"] == "INR"
        assert case_map[cid]["requested_amount"] > 0

    assert case_map["CASE-A"]["requested_amount"] == 1200000
    assert case_map["CASE-E"]["seeded_outcome"] == "defaulted"

    # At least 200 resolved historical decisions
    resolved = repo.list_resolved_decisions()
    assert len(resolved) >= 200

    # Validate a resolved trace and CASE-E pending trace against JSON schema
    schema = json.loads(Path("schemas/decision_trace.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(instance=resolved[0], schema=schema)

    # CASE-E has a pre-seeded pending APPROVE trace
    pending = repo.list_pending_decisions()
    case_e_pending = [t for t in pending if t["case_id"] == "CASE-E"]
    assert len(case_e_pending) == 1
    case_e_trace = case_e_pending[0]
    assert case_e_trace["decision"] == "APPROVE"
    assert case_e_trace["actual_outcome"] is None
    assert case_e_trace["predicted_outcome"] == "repaid"
    assert case_e_trace["uncertainty"]["final_confidence"] == 0.86
    jsonschema.validate(instance=case_e_trace, schema=schema)

    # Sources, policies, required evidence, calibration bins, reliability history
    assert len(repo.get_sources()) == 6
    assert len(repo.get_policies()) == 5
    assert len(repo.get_required_evidence("loan_application")) == 6
    assert len(repo.get_calibration_bins()) == 5
    assert len(repo.get_reliability_history()) > 0


def test_seed_is_deterministic(tmp_path: Path):
    db1 = tmp_path / "seed1.db"
    db2 = tmp_path / "seed2.db"

    seed_database(str(db1))
    seed_database(str(db2))

    repo1 = NirnayRepository(str(db1))
    repo2 = NirnayRepository(str(db2))

    assert len(repo1.list_cases()) == len(repo2.list_cases())
    assert len(repo1.list_resolved_decisions()) == len(repo2.list_resolved_decisions())
    assert len(repo1.list_pending_decisions()) == len(repo2.list_pending_decisions())

    for cid in ("CASE-A", "CASE-B", "CASE-C", "CASE-D", "CASE-E"):
        assert repo1.get_case(cid) == repo2.get_case(cid)
        assert repo1.get_evidence_for_case(cid) == repo2.get_evidence_for_case(cid)


def test_create_custom_case_persists_evidence(tmp_path: Path):
    db_path = tmp_path / "custom.db"
    seed_database(str(db_path))
    repo = NirnayRepository(str(db_path))

    applicant = {
        "applicant_name": "Aarav Mehta",
        "requested_amount": 850000,
        "currency": "INR",
        "purpose": "Small Business Working Capital",
    }
    evidence_items = [
        {
            "source_name": "application_form",
            "evidence_type": "stated_income",
            "content": {"annual_income": 1100000, "currency": "INR"},
            "timestamp": "2026-12-08T10:00:00Z",
        },
        {
            "source_name": "credit_bureau",
            "evidence_type": "credit_score",
            "content": {"score": 745, "bureau": "CIBIL"},
            "timestamp": "2026-12-08T10:01:00Z",
        },
    ]

    case_id = repo.create_custom_case(applicant, evidence_items)
    assert case_id

    saved_case = repo.get_case(case_id)
    assert saved_case is not None
    assert saved_case["applicant_name"] == "Aarav Mehta"
    assert saved_case["requested_amount"] == 850000
    assert saved_case["currency"] == "INR"

    saved_evidence = repo.get_evidence_for_case(case_id)
    assert len(saved_evidence) == 2
    assert saved_evidence[0]["evidence_type"] == "stated_income"
    assert saved_evidence[0]["content"]["annual_income"] == 1100000
    assert saved_evidence[1]["evidence_type"] == "credit_score"
    assert saved_evidence[1]["content"]["score"] == 745


def test_repository_creates_nested_parent_directories(tmp_path: Path):
    nested_db = tmp_path / "nested" / "sub" / "nirnay.db"
    assert not nested_db.parent.exists()
    seed_database(str(nested_db))
    assert nested_db.exists()
    repo = NirnayRepository(str(nested_db))
    assert repo.get_case("CASE-A") is not None


def test_update_source_beta_and_unknown_source_error(tmp_path: Path):
    db_path = tmp_path / "beta.db"
    seed_database(str(db_path))
    repo = NirnayRepository(str(db_path))

    before_history_len = len(repo.get_reliability_history())
    repo.update_source_beta("application_form", 8.0, 5.0, "Default penalty")

    sources = repo.get_sources()
    assert sources["application_form"]["alpha"] == 8.0
    assert sources["application_form"]["beta"] == 5.0
    assert sources["application_form"]["reliability"] == round(8.0 / 13.0, 6)

    history = repo.get_reliability_history()
    assert len(history) == before_history_len + 1
    assert history[-1]["source_name"] == "application_form"
    assert history[-1]["reason"] == "Default penalty"

    with pytest.raises(KeyError, match="Unknown source"):
        repo.update_source_beta("nonexistent_source", 1.0, 1.0, "Should fail")


def test_decision_trace_lookup_and_outcome_resolution(tmp_path: Path):
    db_path = tmp_path / "traces.db"
    seed_database(str(db_path))
    repo = NirnayRepository(str(db_path))

    # Lookup existing and missing traces
    trace = repo.get_decision_trace("TRACE-CASE-E-SEED")
    assert trace is not None
    assert trace["case_id"] == "CASE-E"
    assert repo.get_decision_trace("TRACE-DOES-NOT-EXIST") is None

    # Latest trace for case
    latest = repo.get_latest_trace_for_case("CASE-E")
    assert latest is not None
    assert latest["trace_id"] == "TRACE-CASE-E-SEED"
    assert repo.get_latest_trace_for_case("CASE-DOES-NOT-EXIST") is None

    # Save a newer trace for CASE-E and verify get_latest_trace_for_case returns it
    newer_trace = dict(trace)
    newer_trace["trace_id"] = "TRACE-CASE-E-NEW"
    newer_trace["timestamp"] = "2026-12-08T12:00:00Z"
    repo.save_decision_trace(newer_trace)
    assert repo.get_latest_trace_for_case("CASE-E")["trace_id"] == "TRACE-CASE-E-NEW"

    # Resolve outcome
    attribution = {"blamed_sources": ["application_form"], "reason": "Stated income overstated"}
    repo.update_decision_outcome("TRACE-CASE-E-SEED", "defaulted", attribution)
    resolved_trace = repo.get_decision_trace("TRACE-CASE-E-SEED")
    assert resolved_trace["actual_outcome"] == "defaulted"
    assert resolved_trace["error_attribution"] == attribution

    pending_ids = {t["trace_id"] for t in repo.list_pending_decisions()}
    assert "TRACE-CASE-E-SEED" not in pending_ids

    with pytest.raises(KeyError, match="Unknown trace_id"):
        repo.update_decision_outcome("TRACE-UNKNOWN", "repaid", None)


def test_save_calibration_bins_replaces_existing_bins(tmp_path: Path):
    db_path = tmp_path / "cal.db"
    seed_database(str(db_path))
    repo = NirnayRepository(str(db_path))

    new_bins = [
        {
            "bin_label": "0.5-1.0",
            "bin_low": 0.5,
            "bin_high": 1.0,
            "sample_count": 10,
            "avg_confidence": 0.8,
            "empirical_accuracy": 0.7,
            "calibration_factor": 0.875,
        },
        {
            "bin_label": "0.0-0.5",
            "bin_low": 0.0,
            "bin_high": 0.5,
            "sample_count": 5,
            "avg_confidence": 0.3,
            "empirical_accuracy": 0.4,
            "calibration_factor": 1.3333,
        },
    ]
    repo.save_calibration_bins(new_bins)

    saved = repo.get_calibration_bins()
    assert len(saved) == 2
    assert saved[0]["bin_label"] == "0.0-0.5"
    assert saved[1]["bin_label"] == "0.5-1.0"
