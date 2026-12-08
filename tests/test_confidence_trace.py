"""Tests for confidence calculation, decision rules, and trace schema validation."""

import jsonschema
import pytest

from src.engine.confidence import compute_confidence, decide_final_action
from src.engine.trace import build_and_validate_trace


def _sample_calibration_bins() -> list[dict]:
    return [
        {
            "bin_label": "0.0-0.2",
            "bin_low": 0.0,
            "bin_high": 0.2,
            "sample_count": 10,
            "avg_confidence": 0.15,
            "empirical_accuracy": 0.15,
            "calibration_factor": 1.0,
        },
        {
            "bin_label": "0.2-0.4",
            "bin_low": 0.2,
            "bin_high": 0.4,
            "sample_count": 10,
            "avg_confidence": 0.30,
            "empirical_accuracy": 0.30,
            "calibration_factor": 1.0,
        },
        {
            "bin_label": "0.4-0.6",
            "bin_low": 0.4,
            "bin_high": 0.6,
            "sample_count": 20,
            "avg_confidence": 0.50,
            "empirical_accuracy": 0.50,
            "calibration_factor": 1.0,
        },
        {
            "bin_label": "0.6-0.8",
            "bin_low": 0.6,
            "bin_high": 0.8,
            "sample_count": 30,
            "avg_confidence": 0.70,
            "empirical_accuracy": 0.63,
            "calibration_factor": 0.9,
        },
        {
            "bin_label": "0.8-1.0",
            "bin_low": 0.8,
            "bin_high": 1.0,
            "sample_count": 40,
            "avg_confidence": 0.90,
            "empirical_accuracy": 0.85,
            "calibration_factor": 0.95,
        },
    ]


def test_confidence_formula_and_escalation():
    evidence = [
        {"evidence_id": "EV-1", "source_reliability": 0.90},
        {"evidence_id": "EV-2", "source_reliability": 0.80},
    ]
    claims = [
        {"claim_id": "C1", "evidence_id": "EV-1", "stance": "supports"},
        {"claim_id": "C2", "evidence_id": "EV-2", "stance": "supports"},
    ]
    conflicts = [{"conflict_id": "CONF-001", "severity": "medium", "penalty": 0.15}]
    missing_info = []
    bins = _sample_calibration_bins()

    uncertainty = compute_confidence(
        evidence=evidence,
        claims=claims,
        conflicts=conflicts,
        missing_info=missing_info,
        soft_policy_penalty=0.10,
        llm_stated=0.92,
        calibration_bins=bins,
    )

    assert set(uncertainty.keys()) == {
        "llm_stated",
        "evidence_score",
        "conflict_penalty",
        "missing_penalty",
        "calibration_factor",
        "final_confidence",
    }
    expected_raw = (
        uncertainty["evidence_score"]
        * (1.0 - uncertainty["conflict_penalty"])
        * (1.0 - uncertainty["missing_penalty"])
        * uncertainty["calibration_factor"]
    )
    expected_clamped = max(0.0, min(1.0, round(expected_raw, 4)))
    assert uncertainty["final_confidence"] == pytest.approx(expected_clamped, abs=1e-4)

    # Low confidence -> ESCALATE_TO_HUMAN
    assert (
        decide_final_action(
            proposed_decision="APPROVE",
            hard_override=None,
            final_confidence=0.60,
            conflicts=[],
            missing_info=[],
        )
        == "ESCALATE_TO_HUMAN"
    )
    # High conflict -> ESCALATE_TO_HUMAN even with high confidence
    assert (
        decide_final_action(
            proposed_decision="APPROVE",
            hard_override=None,
            final_confidence=0.85,
            conflicts=[{"conflict_id": "CONF-001", "severity": "high", "penalty": 0.35}],
            missing_info=[],
        )
        == "ESCALATE_TO_HUMAN"
    )
    # Missing info -> ESCALATE_TO_HUMAN even with high confidence
    assert (
        decide_final_action(
            proposed_decision="APPROVE",
            hard_override=None,
            final_confidence=0.85,
            conflicts=[],
            missing_info=[{"source_type": "income_proof", "penalty": 0.30}],
        )
        == "ESCALATE_TO_HUMAN"
    )
    # Hard override -> REJECT regardless of proposal or confidence
    assert (
        decide_final_action(
            proposed_decision="APPROVE",
            hard_override="REJECT",
            final_confidence=0.95,
            conflicts=[],
            missing_info=[],
        )
        == "REJECT"
    )
    # Clean high-confidence decision -> proposed_decision
    assert (
        decide_final_action(
            proposed_decision="APPROVE",
            hard_override=None,
            final_confidence=0.85,
            conflicts=[],
            missing_info=[],
        )
        == "APPROVE"
    )


def test_empty_claims_does_not_divide_by_zero():
    uncertainty = compute_confidence(
        evidence=[{"evidence_id": "EV-1", "source_reliability": 0.9}],
        claims=[],
        conflicts=[],
        missing_info=[],
        soft_policy_penalty=0.0,
        llm_stated=0.80,
        calibration_bins=_sample_calibration_bins(),
    )

    assert uncertainty["evidence_score"] == 0.0
    assert uncertainty["final_confidence"] == 0.0
    assert (
        decide_final_action(
            proposed_decision="APPROVE",
            hard_override=None,
            final_confidence=uncertainty["final_confidence"],
            conflicts=[],
            missing_info=[],
        )
        == "ESCALATE_TO_HUMAN"
    )


def test_trace_validates_against_json_schema():
    uncertainty = compute_confidence(
        evidence=[{"evidence_id": "EV-1", "source_reliability": 0.9}],
        claims=[{"claim_id": "C1", "evidence_id": "EV-1", "stance": "supports"}],
        conflicts=[],
        missing_info=[],
        soft_policy_penalty=0.0,
        llm_stated=0.88,
        calibration_bins=_sample_calibration_bins(),
    )
    trace = build_and_validate_trace(
        case_id="CASE-A",
        provider_used="mock",
        evidence=[{"evidence_id": "EV-1", "source_type": "credit_bureau"}],
        evidence_graph={"nodes": [{"id": "EV-1"}], "edges": []},
        reasoning_path=[{"step": 1, "description": "Strong credit score."}],
        conflicts=[],
        missing_info=[{"source_type": "income_proof", "penalty": 0.30}],
        policy_checks=[{"policy_id": "POL-FRAUD", "passed": True}],
        uncertainty=uncertainty,
        decision="ESCALATE_TO_HUMAN",
        predicted_outcome="repaid",
    )

    assert trace["case_id"] == "CASE-A"
    assert trace["decision"] == "ESCALATE_TO_HUMAN"
    assert trace["missing_info"] == ["income_proof"]
    assert trace["actual_outcome"] is None
    assert trace["error_attribution"] is None

    # Invalid decision enum should fail schema validation
    with pytest.raises(jsonschema.ValidationError):
        build_and_validate_trace(
            case_id="CASE-A",
            provider_used="mock",
            evidence=[],
            evidence_graph={"nodes": [], "edges": []},
            reasoning_path=[],
            conflicts=[],
            missing_info=[],
            policy_checks=[],
            uncertainty=uncertainty,
            decision="INVALID_ACTION",
            predicted_outcome="repaid",
        )
