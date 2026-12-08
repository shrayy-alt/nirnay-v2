"""TDD tests for centralized UI labels and formatting helpers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from ui.format import brier_percent, format_datetime, percent, points, relative_time
from ui.labels import COLUMN_LABELS, TOOLTIPS, VALUE_LABELS, column_label, humanize, value_label


def test_humanize_handles_snake_case_acronyms_empty_and_readable() -> None:
    assert humanize("income_proof") == "Income Proof"
    assert humanize("kyc_verified") == "KYC Verified"
    assert humanize("max_dti_limit") == "Max DTI Limit"
    assert humanize("llm_api_json_ui_id") == "LLM API JSON UI ID"
    assert humanize("ai_decision") == "AI Decision"
    assert humanize("") == ""
    assert humanize(None) == ""
    assert humanize("Already Readable") == "Already Readable"
    assert humanize("unknown_custom_flag") == "Unknown Custom Flag"


def test_all_column_and_value_labels_contain_no_underscores() -> None:
    assert len(COLUMN_LABELS) > 0
    assert len(VALUE_LABELS) > 0
    for key, label in COLUMN_LABELS.items():
        assert "_" not in label, f"COLUMN_LABELS[{key!r}] contains underscore: {label!r}"
    for key, label in VALUE_LABELS.items():
        assert "_" not in label, f"VALUE_LABELS[{key!r}] contains underscore: {label!r}"


def test_known_mappings_match_spec() -> None:
    assert column_label("evidence_id") == "Evidence ID"
    assert column_label("source") == "Source"
    assert column_label("source_type") == "Evidence Type"
    assert column_label("retrieved_at") == "Retrieved On"
    assert column_label("content_hash[:12]") == "Fingerprint"
    assert column_label("source_reliability") == "Reliability"
    assert "SHA-256" in TOOLTIPS["content_hash[:12]"]

    assert value_label("income_proof") == "Income Proof"
    assert value_label("fraud_watchlist") == "Fraud Watchlist"
    assert value_label("bank_statements") == "Bank Statements"
    assert value_label("application_form") == "Application Form"
    assert value_label("employment_registry") == "Employment Registry"
    assert value_label("credit_bureau") == "Credit Bureau"
    assert value_label("fraud_check") == "Fraud Check"
    assert value_label("bank_inflows") == "Bank Inflows"
    assert value_label("stated_income") == "Stated Income"
    assert value_label("employment_status") == "Employment Status"
    assert value_label("credit_score") == "Credit Score"
    assert value_label("ESCALATE_TO_HUMAN") == "Escalate to Human"
    assert value_label("APPROVE") == "Approve"
    assert value_label("REJECT") == "Reject"
    assert value_label("ignored_conflict") == "Ignored Conflict"
    assert value_label("missing_information") == "Missing Information"
    assert value_label("unreliable_source") == "Unreliable Source"
    assert value_label("overconfidence") == "Overconfidence"
    assert value_label("policy_gap") == "Policy Gap"
    assert value_label("reasoning_error") == "Reasoning Error"
    assert value_label("unforeseeable") == "Unforeseeable"


def test_percent_rounding_edges_and_nan_none() -> None:
    assert percent(0.8095) == "81%"
    assert percent(0.95) == "95%"
    assert percent(0.8) == "80%"
    assert percent(0.0) == "0%"
    assert percent(1.0) == "100%"
    assert percent(None) == "—"
    assert percent(float("nan")) == "—"


def test_points_deltas_and_nan_none() -> None:
    assert points(0.04) == "+4 pts"
    assert points(-0.02) == "-2 pts"
    assert points(0.0) == "0 pts"
    assert points(None) == "—"
    assert points(float("nan")) == "—"


def test_brier_percent_formatting() -> None:
    assert brier_percent(0.12) == "12%"
    assert brier_percent(0.1674) == "17%"
    assert brier_percent(None) == "—"


def test_format_datetime_and_relative_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DISPLAY_TIMEZONE", raising=False)
    # 06:47:15 UTC + 05:30 IST = 12:17:15 PM
    assert format_datetime("2026-12-08T06:47:15Z") == "8 Dec 2026, 12:17 PM"
    assert format_datetime(None) == "—"
    assert format_datetime("") == "—"

    now = datetime(2026, 12, 8, 7, 0, 0, tzinfo=timezone.utc)
    five_min_ago = (now - timedelta(minutes=5)).isoformat().replace("+00:00", "Z")
    assert relative_time(five_min_ago, now=now) == "5 min ago"
