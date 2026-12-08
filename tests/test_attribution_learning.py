"""Tests for error attribution, Beta reliability updates, and calibration learning."""

from __future__ import annotations

import pytest

from src.engine.attribution import attribute_error
from src.engine.confidence import compute_confidence
from src.engine.learning import (
    compute_brier_score,
    recompute_calibration_bins,
    update_source_reliabilities,
)


def _case_e_trace() -> dict:
    return {
        "trace_id": "TRACE-CASE-E-SEED",
        "case_id": "CASE-E",
        "evidence": [
            {
                "evidence_id": "EV-CASE-E-01",
                "source_name": "application_form",
                "evidence_type": "stated_income",
                "source_reliability": 0.65,
                "content": {"annual_income": 1500000, "currency": "INR"},
            },
            {
                "evidence_id": "EV-CASE-E-02",
                "source_name": "credit_bureau",
                "evidence_type": "credit_score",
                "source_reliability": 0.90,
                "content": {"score": 740, "dti": 0.30},
            },
            {
                "evidence_id": "EV-CASE-E-03",
                "source_name": "bank_statements",
                "evidence_type": "bank_inflows",
                "source_reliability": 0.85,
                "content": {"annual_inflow": 1420000, "currency": "INR"},
            },
            {
                "evidence_id": "EV-CASE-E-06",
                "source_name": "income_proof",
                "evidence_type": "income_proof",
                "source_reliability": 0.88,
                "content": {"itr_verified_income": 1450000, "currency": "INR"},
            },
        ],
        "reasoning_path": [
            {
                "step": 1,
                "claim": "CIBIL 740 and DTI 0.30 satisfy policy thresholds.",
                "supporting_evidence": ["EV-CASE-E-02"],
            },
            {
                "step": 2,
                "claim": "Stated income aligns with bank inflows and ITR.",
                "supporting_evidence": ["EV-CASE-E-01", "EV-CASE-E-03", "EV-CASE-E-06"],
            },
        ],
        "conflicts": [],
        "missing_info": [],
        "policy_checks": [
            {"policy_id": "POL-001", "passed": True, "detail": "CIBIL 740 >= 650"},
            {"policy_id": "POL-002", "passed": True, "detail": "DTI 0.30 <= 0.45"},
        ],
        "uncertainty": {
            "llm_stated": 0.88,
            "evidence_score": 0.85,
            "conflict_penalty": 0.0,
            "missing_penalty": 0.0,
            "calibration_factor": 1.0,
            "final_confidence": 0.86,
        },
        "decision": "APPROVE",
        "predicted_outcome": "repaid",
        "actual_outcome": None,
        "error_attribution": None,
    }


def test_error_attribution_precedence():
    """ignored_conflict beats overconfidence, and Case E triggers overconfidence."""
    case_e = _case_e_trace()
    assert attribute_error(case_e, "repaid") is None

    case_e_attr = attribute_error(case_e, "defaulted")
    assert case_e_attr is not None
    assert case_e_attr["category"] == "overconfidence"
    assert isinstance(case_e_attr["explanation"], str) and case_e_attr["explanation"]

    # Add an ignored conflict to the same high-confidence approved trace
    ignored_conflict_trace = {
        **_case_e_trace(),
        "conflicts": [
            {
                "conflict_type": "income_mismatch",
                "severity": "high",
                "description": "Stated income disagrees with bank inflows.",
            }
        ],
        "decision": "APPROVE",
    }
    conflict_attr = attribute_error(ignored_conflict_trace, "defaulted")
    assert conflict_attr is not None
    assert conflict_attr["category"] == "ignored_conflict"

    # missing_information beats unreliable_source and overconfidence
    missing_trace = {
        **_case_e_trace(),
        "missing_info": ["income_proof"],
    }
    assert attribute_error(missing_trace, "defaulted")["category"] == "missing_information"

    # unreliable_source beats overconfidence
    unreliable_trace = _case_e_trace()
    unreliable_trace["evidence"][0]["source_reliability"] = 0.45
    assert attribute_error(unreliable_trace, "defaulted")["category"] == "unreliable_source"

    # policy_gap when all policies pass but borderline DTI > 0.40 or credit < 680
    policy_gap_trace = _case_e_trace()
    policy_gap_trace["uncertainty"] = {"llm_stated": 0.70, "final_confidence": 0.68}
    policy_gap_trace["evidence"][1]["content"] = {"score": 670, "dti": 0.42}
    assert attribute_error(policy_gap_trace, "defaulted")["category"] == "policy_gap"

    # reasoning_error when evidence is complete, reliable, conflict-free, and not borderline
    reasoning_trace = _case_e_trace()
    reasoning_trace["uncertainty"] = {"llm_stated": 0.70, "final_confidence": 0.68}
    assert attribute_error(reasoning_trace, "defaulted")["category"] == "reasoning_error"

    # unforeseeable fallback when conflicts existed on an escalated decision
    unforeseeable_trace = _case_e_trace()
    unforeseeable_trace["decision"] = "ESCALATE_TO_HUMAN"
    unforeseeable_trace["conflicts"] = [{"conflict_type": "minor", "severity": "low"}]
    unforeseeable_trace["uncertainty"] = {"llm_stated": 0.65, "final_confidence": 0.60}
    assert attribute_error(unforeseeable_trace, "defaulted")["category"] == "unforeseeable"


def test_beta_update_negative_evidence_alignment():
    """Negative/warning evidence aligns with 'defaulted' and increments alpha."""
    trace = {
        "trace_id": "TRACE-NEG-1",
        "evidence": [
            {
                "evidence_id": "EV-FRAUD",
                "source_name": "fraud_watchlist",
                "evidence_type": "fraud_check",
                "content": {"flagged": True, "watchlist_hits": 1},
            }
        ],
        "reasoning_path": [
            {"step": 1, "claim": "Fraud hit", "supporting_evidence": ["EV-FRAUD"]}
        ],
        "predicted_outcome": "defaulted",
    }
    sources = {"fraud_watchlist": {"source_name": "fraud_watchlist", "alpha": 9.0, "beta": 1.0}}
    updates = update_source_reliabilities(trace, "defaulted", sources)
    assert len(updates) == 1
    assert updates[0]["aligned"] is True
    assert updates[0]["alpha"] == pytest.approx(10.0)
    assert updates[0]["beta"] == pytest.approx(1.0)


def test_beta_update_shifts_reliability():
    """Misaligned source increments beta and lowers reliability; aligned increments alpha."""
    trace = _case_e_trace()
    sources = {
        "application_form": {"source_name": "application_form", "alpha": 6.5, "beta": 3.5},
        "credit_bureau": {"source_name": "credit_bureau", "alpha": 9.0, "beta": 1.0},
        "bank_statements": {"source_name": "bank_statements", "alpha": 8.5, "beta": 1.5},
        "income_proof": {"source_name": "income_proof", "alpha": 8.8, "beta": 1.2},
    }

    # Misaligned: positive evidence when actual_outcome is "defaulted"
    misaligned_updates = update_source_reliabilities(trace, "defaulted", sources)
    assert len(misaligned_updates) == 4
    by_name = {u["source_name"]: u for u in misaligned_updates}
    assert by_name["credit_bureau"]["alpha"] == pytest.approx(9.0)
    assert by_name["credit_bureau"]["beta"] == pytest.approx(2.0)
    assert by_name["credit_bureau"]["after_reliability"] < by_name["credit_bureau"]["before_reliability"]

    # Aligned: positive evidence when actual_outcome is "repaid"
    aligned_updates = update_source_reliabilities(trace, "repaid", sources)
    aligned_by_name = {u["source_name"]: u for u in aligned_updates}
    assert aligned_by_name["credit_bureau"]["alpha"] == pytest.approx(10.0)
    assert aligned_by_name["credit_bureau"]["beta"] == pytest.approx(1.0)
    assert aligned_by_name["credit_bureau"]["after_reliability"] > aligned_by_name["credit_bureau"]["before_reliability"]


def test_brier_score_and_calibration_bins():
    """Verify exact Brier score calculation and 5-bin calibration output."""
    resolved = [
        {
            "uncertainty": {"final_confidence": 0.9},
            "predicted_outcome": "repaid",
            "actual_outcome": "repaid",
        },
        {
            "uncertainty": {"final_confidence": 0.8},
            "predicted_outcome": "repaid",
            "actual_outcome": "defaulted",
        },
        {
            "uncertainty": {"final_confidence": 0.3},
            "predicted_outcome": "defaulted",
            "actual_outcome": "defaulted",
        },
    ]
    # Brier = ((0.9 - 1)^2 + (0.8 - 0)^2 + (0.3 - 1)^2) / 3 = (0.01 + 0.64 + 0.49) / 3 = 1.14 / 3 = 0.38
    assert compute_brier_score(resolved) == pytest.approx(0.38, abs=1e-6)
    assert compute_brier_score([]) == 0.0

    bins = recompute_calibration_bins(resolved)
    assert len(bins) == 5
    assert [b["bin_label"] for b in bins] == [
        "0.0-0.2",
        "0.2-0.4",
        "0.4-0.6",
        "0.6-0.8",
        "0.8-1.0",
    ]
    bin_02_04 = bins[1]
    assert bin_02_04["sample_count"] == 1
    assert bin_02_04["avg_confidence"] == pytest.approx(0.3, abs=1e-4)
    assert bin_02_04["empirical_accuracy"] == pytest.approx(1.0, abs=1e-4)

    bin_08_10 = bins[4]
    assert bin_08_10["sample_count"] == 2
    assert bin_08_10["avg_confidence"] == pytest.approx(0.85, abs=1e-4)
    assert bin_08_10["empirical_accuracy"] == pytest.approx(0.5, abs=1e-4)
    assert bin_08_10["calibration_factor"] == pytest.approx(0.5 / 0.85, abs=1e-4)

    # Compatible with compute_confidence
    conf = compute_confidence(
        evidence=[],
        claims=[],
        conflicts=[],
        missing_info=[],
        soft_policy_penalty=0.0,
        llm_stated=0.8,
        calibration_bins=bins,
    )
    assert "final_confidence" in conf


def test_nullable_and_out_of_range_confidence_guards():
    """Verify safe_float handling for None/invalid uncertainty values and [0, 1] clamping."""
    trace_with_nulls = {
        **_case_e_trace(),
        "uncertainty": {"llm_stated": None, "final_confidence": "bad-float"},
    }
    attr = attribute_error(trace_with_nulls, "defaulted")
    assert attr is not None
    assert attr["category"] == "reasoning_error"

    edge_resolved = [
        {
            "uncertainty": {"final_confidence": None},
            "predicted_outcome": "repaid",
            "actual_outcome": "repaid",
        },
        {
            "uncertainty": {"final_confidence": 1.35},
            "predicted_outcome": "repaid",
            "actual_outcome": "repaid",
        },
    ]
    bins = recompute_calibration_bins(edge_resolved)
    assert bins[0]["sample_count"] == 1
    assert bins[0]["avg_confidence"] == pytest.approx(0.0, abs=1e-4)
    assert bins[4]["sample_count"] == 1
    assert bins[4]["avg_confidence"] == pytest.approx(1.0, abs=1e-4)
    assert compute_brier_score(edge_resolved) == pytest.approx(0.5, abs=1e-6)
