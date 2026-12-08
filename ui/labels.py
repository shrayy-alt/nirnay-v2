"""Centralized human-readable display labels for Nirnay UI."""

from __future__ import annotations

_ACRONYMS: set[str] = {"ID", "KYC", "DTI", "LLM", "AI", "API", "JSON", "UI", "INR", "CIBIL", "ITR", "PII", "CPP", "SQL", "DA"}

COLUMN_LABELS: dict[str, str] = {
    "evidence_id": "Evidence ID",
    "source": "Source",
    "source_name": "Source",
    "source_type": "Evidence Type",
    "evidence_type": "Evidence Type",
    "retrieved_at": "Retrieved On",
    "content_hash": "Fingerprint",
    "content_hash[:12]": "Fingerprint",
    "source_reliability": "Reliability",
    "reliability": "Reliability",
    "alpha": "Positive Count",
    "beta": "Negative Count",
    "policy_id": "Policy ID",
    "name": "Policy Rule",
    "rule_type": "Rule Type",
    "passed": "Status",
    "action_taken": "Action Taken",
    "details": "Details",
    "before_reliability": "Before Reliability",
    "after_reliability": "After Reliability",
    "aligned": "Aligned With Outcome",
    "bin_label": "Confidence Range",
    "sample_count": "Cases",
    "avg_confidence": "Avg Predicted Confidence",
    "empirical_accuracy": "Actual Accuracy",
    "calibration_factor": "Calibration Factor",
    "overall_match": "Overall Match",
    "job_id": "Job ID",
    "criterion": "Criterion",
    "score": "Score",
    "verified": "Verified?",
    "scored_by": "Scored By",
    "flags": "Flags",
    "candidate": "Candidate",
    "decision": "Decision",
    "confidence": "Confidence",
    "reviewer": "Reviewer",
    "action": "Action",
    "reason": "Reason",
    "timestamp": "Timestamp",
    "rubric_version": "Rubric Version",
}

TOOLTIPS: dict[str, str] = {
    "content_hash[:12]": (
        "First 12 characters of the SHA-256 hash of the evidence content. "
        "Proves the evidence was not altered."
    ),
    "calibration_error": "Brier score × 100 (lower is better; 0% means perfect calibration).",
}

VALUE_LABELS: dict[str, str] = {
    # Sources & evidence types
    "income_proof": "Income Proof",
    "fraud_watchlist": "Fraud Watchlist",
    "bank_statements": "Bank Statements",
    "application_form": "Application Form",
    "employment_registry": "Employment Registry",
    "credit_bureau": "Credit Bureau",
    "applicant_stated": "Applicant Stated",
    "kyc": "KYC Verification",
    "fraud_check": "Fraud Check",
    "bank_inflows": "Bank Inflows",
    "stated_income": "Stated Income",
    "employment_status": "Employment Status",
    "credit_score": "Credit Score",
    # Decisions & outcomes
    "APPROVE": "Approve",
    "REJECT": "Reject",
    "ESCALATE_TO_HUMAN": "Escalate to Human",
    "repaid": "Repaid",
    "defaulted": "Defaulted",
    "pending": "Pending",
    # Error attribution categories
    "ignored_conflict": "Ignored Conflict",
    "missing_information": "Missing Information",
    "unreliable_source": "Unreliable Source",
    "overconfidence": "Overconfidence",
    "policy_gap": "Policy Gap",
    "reasoning_error": "Reasoning Error",
    "unforeseeable": "Unforeseeable",
    # Policy rule types & severity
    "hard": "Hard Block",
    "soft": "Soft Warning",
    "high": "High",
    "medium": "Medium",
    "low": "Low",
    "min_credit_score": "Minimum Credit Score",
    "max_dti": "Maximum Debt-to-Income",
    "fraud_flag": "Fraud Watchlist Check",
    "income_conflict": "Income Consistency Check",
    "min_confidence": "Minimum Confidence Gate",
    "credit_warn": "Credit Score Advisory",
    "min_tenure": "Minimum Employment Tenure",
    # LLM providers & health
    "anthropic": "Claude",
    "gemini": "Gemini",
    "mock": "Offline",
    "ready": "Ready",
    "unconfigured": "Unconfigured",
    "error": "Error",
    # Graph relations & node types
    "supports": "Supports",
    "contradicts": "Contradicts",
    "requires": "Requires",
    "other": "Other",
    "evidence": "Evidence",
    "claim": "Claim",
    "policy": "Policy",
    "decision": "Decision",
    "candidate": "Candidate",
    "supported_by": "Supported By",
    # Recruitment decisions, sources, outcomes, error categories & reviews
    "RECOMMENDED": "Recommended",
    "NEEDS_REVIEW": "Needs Review",
    "NOT_RECOMMENDED": "Not Recommended",
    "resume": "Resume",
    "portfolio_repos": "Portfolio Repos",
    "coding_test": "Coding Test",
    "interview_scorecard": "Interview Scorecard",
    "employment_verification": "Employment Verification",
    "education_verification": "Education Verification",
    "reference_checks": "Reference Checks",
    "strong": "Strong",
    "meets": "Meets",
    "below": "Below",
    "left_early": "Left Within 6 Months",
    "rubric_gap": "Rubric Gap",
    "override_correct": "Override Correct",
    "override_wrong": "Override Wrong",
    "pending_recruiter_confirmation": "Pending Recruiter Confirmation",
    "confirmed": "Confirmed",
    "overridden": "Overridden",
    "not_required": "Not Required",
    "reviewed": "Reviewed",
    "POL-REC-BLIND": "Blind Screening Check",
    "POL-REC-UNVERIFIED": "Unverified Evidence Cap",
    "POL-REC-MUST-HAVE": "Must-Have Requirements Gate",
    "POL-REC-CONFLICT": "Cross-Source Conflict Check",
    "experience_mismatch": "Experience Mismatch",
    "degree_mismatch": "Degree Mismatch",
    "skill_test_contradiction": "Skill vs Coding Test Contradiction",
    "SOFT_PENALTY": "Soft Penalty",
    "PASS": "Passed",
    "recruitment_screening": "Recruitment Screening",
    "loans": "Loan Approval",
    "recruitment": "Recruitment",
}


def humanize(text: str | None) -> str:
    """Convert raw snake_case/UPPER_CASE strings into readable Title Case with acronyms preserved."""
    if text is None:
        return ""
    raw = str(text).strip()
    if not raw:
        return ""
    if "_" not in raw and not raw.isupper():
        return raw
    words = raw.replace("_", " ").split()
    formatted: list[str] = []
    for word in words:
        upper = word.upper()
        if upper in _ACRONYMS:
            formatted.append(upper)
        else:
            formatted.append(word.capitalize())
    return " ".join(formatted)


def column_label(key: str) -> str:
    """Look up a display header for a dataframe column key."""
    return COLUMN_LABELS.get(key, humanize(key))


def value_label(value: str | None) -> str:
    """Look up a display label for a categorical value, falling back to humanize()."""
    if value is None:
        return "—"
    raw = str(value).strip()
    if not raw:
        return "—"
    if raw in VALUE_LABELS:
        return VALUE_LABELS[raw]
    lower = raw.lower()
    if lower in VALUE_LABELS:
        return VALUE_LABELS[lower]
    return humanize(raw)


def clean_display_text(text: str | None) -> str:
    """Replace any embedded snake_case tokens or 0.xx decimal scores in prose for UI display."""
    import re

    if not text:
        return ""
    s = str(text)
    s = re.sub(
        r"(?<!\d)(0\.\d{1,4})(?!\d)",
        lambda m: f"{round(float(m.group(1)) * 100):.0f}%",
        s,
    )
    s = re.sub(
        r"\b([a-z]+_[a-z0-9_]+)\b",
        lambda m: VALUE_LABELS.get(m.group(1), humanize(m.group(1))),
        s,
    )
    s = re.sub(
        r"\b([A-Z]+(?:_[A-Z0-9]+)+)\b",
        lambda m: VALUE_LABELS.get(m.group(1), humanize(m.group(1))),
        s,
    )
    return s
