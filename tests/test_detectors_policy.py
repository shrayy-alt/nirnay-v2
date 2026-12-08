"""Unit tests for conflict detector, missing-info detector, and policy engine."""

from __future__ import annotations

from src.engine.conflict_detector import detect_conflicts
from src.engine.missing_info import detect_missing_info
from src.engine.policy_engine import evaluate_policies


def test_detect_conflicts_flags_income_mismatch() -> None:
    evidence = [
        {
            "evidence_id": "EV-CASE-B-01",
            "evidence_type": "stated_income",
            "content": {"annual_income": 1400000, "currency": "INR"},
        },
        {
            "evidence_id": "EV-CASE-B-03",
            "evidence_type": "bank_inflows",
            "content": {"annual_inflow": 620000, "currency": "INR"},
        },
    ]
    conflicts = detect_conflicts(evidence)
    assert len(conflicts) == 1
    conflict = conflicts[0]
    assert conflict["severity"] == "high"
    assert conflict["penalty"] == 0.35
    assert set(conflict["evidence_ids"]) == {"EV-CASE-B-01", "EV-CASE-B-03"}
    assert conflict["field"] == "annual_income"


def test_detect_conflicts_flags_medium_income_mismatch() -> None:
    evidence = [
        {
            "id": "EV-1",
            "source_type": "applicant_stated",
            "content": {"stated_annual_income": 1000000},
        },
        {
            "id": "EV-2",
            "source_type": "bank_statements",
            "content": {"verified_annual_income": 750000},
        },
    ]
    conflicts = detect_conflicts(evidence)
    assert len(conflicts) == 1
    assert conflicts[0]["severity"] == "medium"
    assert conflicts[0]["penalty"] == 0.15


def test_detect_conflicts_zero_income_guard() -> None:
    zero_evidence = [
        {
            "id": "EV-1",
            "source_type": "applicant_stated",
            "content": {"stated_annual_income": 0},
        },
        {
            "id": "EV-2",
            "source_type": "bank_statements",
            "content": {"verified_annual_income": 0},
        },
    ]
    assert detect_conflicts(zero_evidence) == []

    mismatch_evidence = [
        {
            "id": "EV-1",
            "source_type": "applicant_stated",
            "content": {"stated_annual_income": 500000},
        },
        {
            "id": "EV-2",
            "source_type": "bank_statements",
            "content": {"verified_annual_income": 0},
        },
    ]
    conflicts = detect_conflicts(mismatch_evidence)
    assert len(conflicts) == 1
    assert conflicts[0]["severity"] == "high"


def test_detect_conflicts_kyc_mismatch_only_cites_claiming_stated() -> None:
    evidence = [
        {
            "evidence_id": "EV-STATED-NO-KYC",
            "evidence_type": "stated_income",
            "content": {"annual_income": 1000000},
        },
        {
            "evidence_id": "EV-STATED-KYC",
            "evidence_type": "applicant_stated",
            "content": {"kyc_verified": True},
        },
        {
            "evidence_id": "EV-KYC",
            "evidence_type": "kyc",
            "content": {"status": "mismatch"},
        },
    ]
    conflicts = detect_conflicts(evidence)
    assert len(conflicts) == 1
    assert conflicts[0]["field"] == "kyc_status"
    assert conflicts[0]["severity"] == "high"
    assert set(conflicts[0]["evidence_ids"]) == {"EV-STATED-KYC", "EV-KYC"}


def test_detect_conflicts_default_contradiction() -> None:
    evidence = [
        {
            "id": "EV-STATED",
            "source_type": "applicant_stated",
            "content": {"declared_defaults": 0},
        },
        {
            "id": "EV-BUREAU",
            "source_type": "credit_bureau",
            "content": {"credit_score": 680, "recent_defaults": 2},
        },
    ]
    conflicts = detect_conflicts(evidence)
    assert len(conflicts) == 1
    assert conflicts[0]["field"] == "defaults"
    assert conflicts[0]["severity"] == "high"
    assert set(conflicts[0]["evidence_ids"]) == {"EV-STATED", "EV-BUREAU"}


def test_detect_missing_info_flags_absent_income_proof() -> None:
    evidence = [
        {"evidence_id": "EV-1", "evidence_type": "stated_income", "content": {}},
        {"evidence_id": "EV-2", "evidence_type": "credit_score", "content": {}},
        {"evidence_id": "EV-3", "evidence_type": "bank_inflows", "content": {}},
        {"evidence_id": "EV-4", "evidence_type": "employment_status", "content": {}},
        {"evidence_id": "EV-5", "evidence_type": "fraud_check", "content": {}},
    ]
    required = [
        "stated_income",
        "credit_score",
        "bank_inflows",
        "employment_status",
        "fraud_check",
        "income_proof",
    ]
    missing = detect_missing_info(evidence, required)
    assert len(missing) == 1
    assert missing[0]["source_type"] == "income_proof"
    assert missing[0]["penalty"] == 0.30


def test_policy_engine_hard_block_overrides_approve() -> None:
    evidence = [
        {
            "id": "EV-1",
            "source_type": "fraud_watchlist",
            "content": {"hit": True},
        },
        {
            "id": "EV-2",
            "source_type": "credit_bureau",
            "content": {"credit_score": 780, "debt_to_income": 0.20},
        },
    ]
    result = evaluate_policies(evidence, policies=[], proposed_decision="APPROVE")
    assert result["hard_override"] == "REJECT"
    assert any(
        c["policy_id"] in ("POL-FRAUD", "POL-003") and not c["passed"]
        for c in result["checks"]
    )


def test_policy_engine_min_credit_score_and_max_dti_hard_blocks() -> None:
    low_score_ev = [
        {
            "evidence_id": "EV-1",
            "evidence_type": "credit_score",
            "content": {"score": None, "credit_score": 540, "dti": 0.25},
        }
    ]
    low_score_res = evaluate_policies(low_score_ev, policies=[], proposed_decision="APPROVE")
    assert low_score_res["hard_override"] == "REJECT"
    assert any(
        c["policy_id"] == "POL-CREDIT-FLOOR" and not c["passed"]
        for c in low_score_res["checks"]
    )

    high_dti_ev = [
        {
            "evidence_id": "EV-2",
            "evidence_type": "credit_score",
            "content": {"score": 740, "dti": 0.62},
        }
    ]
    high_dti_res = evaluate_policies(high_dti_ev, policies=[], proposed_decision="APPROVE")
    assert high_dti_res["hard_override"] == "REJECT"
    assert any(
        c["policy_id"] == "POL-MAX-DTI" and not c["passed"]
        for c in high_dti_res["checks"]
    )


def test_policy_engine_soft_rule_adds_penalty_without_override() -> None:
    evidence = [
        {
            "evidence_id": "EV-1",
            "evidence_type": "credit_score",
            "content": {"score": 620, "dti": 0.30},
        },
        {
            "evidence_id": "EV-2",
            "evidence_type": "fraud_check",
            "content": {"flagged": False},
        },
        {
            "evidence_id": "EV-3",
            "evidence_type": "employment_status",
            "content": {"tenure_months": 24},
        },
    ]
    result = evaluate_policies(evidence, policies=[], proposed_decision="APPROVE")
    assert result["hard_override"] is None
    assert result["soft_penalty"] == 0.10
    assert any(
        c["policy_id"] == "POL-CREDIT-WARN" and not c["passed"]
        for c in result["checks"]
    )


def test_policy_engine_min_tenure_soft_penalty() -> None:
    evidence = [
        {
            "evidence_id": "EV-1",
            "evidence_type": "credit_score",
            "content": {"score": 760, "dti": 0.20},
        },
        {
            "evidence_id": "EV-2",
            "evidence_type": "employment_status",
            "content": {"tenure_months": 3},
        },
    ]
    result = evaluate_policies(evidence, policies=[], proposed_decision="APPROVE")
    assert result["hard_override"] is None
    assert result["soft_penalty"] == 0.08
    assert any(
        c["policy_id"] == "POL-TENURE" and not c["passed"]
        for c in result["checks"]
    )


def test_policy_engine_conservative_aggregation_and_explicit_action() -> None:
    evidence = [
        {
            "evidence_id": "EV-1",
            "evidence_type": "credit_score",
            "content": {"score": 760, "dti": 0.20},
        },
        {
            "evidence_id": "EV-2",
            "evidence_type": "credit_score",
            "content": {"score": 610, "dti": 0.35},
        },
    ]
    explicit_reject_policy = [
        {
            "policy_id": "POL-STRICT-WARN",
            "name": "Strict Credit Band",
            "rule_type": "credit_warn",
            "threshold": {"min_score": 580, "warn_below": 660},
            "action": "REJECT",
        }
    ]
    result = evaluate_policies(
        evidence, policies=explicit_reject_policy, proposed_decision="APPROVE"
    )
    assert result["hard_override"] == "REJECT"
    assert result["soft_penalty"] == 0.0


def test_policy_engine_seeded_policies_compatibility() -> None:
    evidence = [
        {
            "evidence_id": "EV-CASE-D-02",
            "evidence_type": "credit_score",
            "content": {"score": 690, "dti": 0.39},
        },
        {
            "evidence_id": "EV-CASE-D-05",
            "evidence_type": "fraud_check",
            "content": {"flagged": True, "watchlist_hits": 2},
        },
    ]
    seeded_policies = [
        {
            "policy_id": "POL-001",
            "name": "Minimum Credit Score",
            "rule_type": "min_credit_score",
            "threshold": {"min_score": 650},
            "action": "REJECT",
        },
        {
            "policy_id": "POL-002",
            "name": "Maximum Debt-to-Income Ratio",
            "rule_type": "max_dti",
            "threshold": {"max_dti": 0.45},
            "action": "REJECT",
        },
        {
            "policy_id": "POL-003",
            "name": "Fraud Watchlist Zero Tolerance",
            "rule_type": "fraud_flag",
            "threshold": {"allow_flagged": False},
            "action": "REJECT",
        },
    ]
    result = evaluate_policies(
        evidence, policies=seeded_policies, proposed_decision="APPROVE"
    )
    assert result["hard_override"] == "REJECT"
    pol3 = next(c for c in result["checks"] if c["policy_id"] == "POL-003")
    assert pol3["passed"] is False
    assert pol3["action_taken"] == "REJECT"
