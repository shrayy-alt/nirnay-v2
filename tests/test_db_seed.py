import json
from pathlib import Path

import jsonschema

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
