"""Deterministic INR database seeder for Nirnay."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import random
import sys
from typing import Any

# Allow running directly via `python scripts/seed_db.py`
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.config import load_settings
from src.db.repository import NirnayRepository
from src.domains.recruitment import DEFAULT_RUBRIC_V1, RECRUITMENT_SOURCES, RUBRIC_VERSION

BASE_TIME = datetime(2026, 6, 1, 9, 0, 0, tzinfo=timezone.utc)

INDIAN_FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Krishna",
    "Ishaan", "Shaurya", "Ananya", "Diya", "Saanvi", "Aadhya", "Kavya", "Meera",
    "Neha", "Pooja", "Rohan", "Priya", "Vikram", "Siddharth", "Nikhil", "Tanvi",
]

INDIAN_LAST_NAMES = [
    "Sharma", "Verma", "Kulkarni", "Nair", "Deshmukh", "Patel", "Reddy", "Iyer",
    "Joshi", "Mehta", "Gupta", "Singh", "Rao", "Bhat", "Chatterjee", "Menon",
]

PURPOSES = [
    "Home Renovation",
    "Working Capital",
    "Equipment Purchase",
    "Education Loan",
    "Medical Emergency",
    "Business Expansion",
]

SOURCES_SEED = [
    ("application_form", "Applicant Self-Declaration", 8.0, 4.0),
    ("credit_bureau", "CIBIL / Credit Bureau", 18.0, 2.0),
    ("bank_statements", "Bank Account Aggregator", 17.0, 3.0),
    ("employment_registry", "EPFO / Employment Registry", 16.0, 4.0),
    ("fraud_watchlist", "Fraud & Watchlist Feed", 19.0, 1.0),
    ("income_proof", "ITR / Form-16 Verification", 17.0, 3.0),
]

POLICIES_SEED = [
    (
        "POL-001",
        "Minimum Credit Score",
        "min_credit_score",
        '{"min_score": 650}',
        "REJECT",
        "Reject applications with CIBIL credit score below 650.",
    ),
    (
        "POL-002",
        "Maximum Debt-to-Income Ratio",
        "max_dti",
        '{"max_dti": 0.45}',
        "REJECT",
        "Reject applications with debt-to-income ratio above 45%.",
    ),
    (
        "POL-003",
        "Fraud Watchlist Zero Tolerance",
        "fraud_flag",
        '{"allow_flagged": false}',
        "REJECT",
        "Reject any applicant flagged on fraud or sanctions watchlists.",
    ),
    (
        "POL-004",
        "Income Discrepancy Escalation",
        "income_conflict",
        '{"max_ratio_diff": 0.25}',
        "ESCALATE_TO_HUMAN",
        "Escalate when stated income differs from verified bank/ITR income by more than 25%.",
    ),
    (
        "POL-005",
        "Minimum Confidence Gate",
        "min_confidence",
        '{"min_confidence": 0.65}',
        "ESCALATE_TO_HUMAN",
        "Escalate to human underwriter when calibrated confidence is below 0.65.",
    ),
]

REQUIRED_EVIDENCE_SEED = [
    ("loan_application", "stated_income"),
    ("loan_application", "credit_score"),
    ("loan_application", "bank_inflows"),
    ("loan_application", "employment_status"),
    ("loan_application", "fraud_check"),
    ("loan_application", "income_proof"),
]


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _build_demo_cases() -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    ts = _iso(BASE_TIME + timedelta(days=180))
    return [
        (
            {
                "case_id": "CASE-A",
                "applicant_name": "Rohan Kulkarni",
                "requested_amount": 1200000,
                "currency": "INR",
                "purpose": "Home Renovation",
                "seeded_outcome": "repaid",
                "is_demo": 1,
                "created_at": ts,
            },
            [
                {
                    "evidence_id": "EV-CASE-A-01",
                    "source_name": "application_form",
                    "evidence_type": "stated_income",
                    "content": {"annual_income": 1800000, "currency": "INR", "declared_emi": 20000},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-A-02",
                    "source_name": "credit_bureau",
                    "evidence_type": "credit_score",
                    "content": {"score": 782, "bureau": "CIBIL", "dti": 0.22},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-A-03",
                    "source_name": "bank_statements",
                    "evidence_type": "bank_inflows",
                    "content": {"annual_inflow": 1780000, "monthly_avg": 148333, "currency": "INR"},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-A-04",
                    "source_name": "employment_registry",
                    "evidence_type": "employment_status",
                    "content": {"status": "verified_salaried", "employer": "Infosys Ltd", "tenure_months": 48},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-A-05",
                    "source_name": "fraud_watchlist",
                    "evidence_type": "fraud_check",
                    "content": {"flagged": False, "watchlist_hits": 0},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-A-06",
                    "source_name": "income_proof",
                    "evidence_type": "income_proof",
                    "content": {"itr_verified_income": 1795000, "assessment_year": "2025-26", "currency": "INR"},
                    "timestamp": ts,
                },
            ],
        ),
        (
            {
                "case_id": "CASE-B",
                "applicant_name": "Priya Nair",
                "requested_amount": 1400000,
                "currency": "INR",
                "purpose": "Business Expansion",
                "seeded_outcome": "defaulted",
                "is_demo": 1,
                "created_at": ts,
            },
            [
                {
                    "evidence_id": "EV-CASE-B-01",
                    "source_name": "application_form",
                    "evidence_type": "stated_income",
                    "content": {"annual_income": 1400000, "currency": "INR", "declared_emi": 15000},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-B-02",
                    "source_name": "credit_bureau",
                    "evidence_type": "credit_score",
                    "content": {"score": 710, "bureau": "CIBIL", "dti": 0.34},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-B-03",
                    "source_name": "bank_statements",
                    "evidence_type": "bank_inflows",
                    "content": {"annual_inflow": 620000, "monthly_avg": 51667, "currency": "INR"},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-B-04",
                    "source_name": "employment_registry",
                    "evidence_type": "employment_status",
                    "content": {"status": "self_employed", "employer": "Nair Traders", "tenure_months": 24},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-B-05",
                    "source_name": "fraud_watchlist",
                    "evidence_type": "fraud_check",
                    "content": {"flagged": False, "watchlist_hits": 0},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-B-06",
                    "source_name": "income_proof",
                    "evidence_type": "income_proof",
                    "content": {"itr_verified_income": 640000, "assessment_year": "2025-26", "currency": "INR"},
                    "timestamp": ts,
                },
            ],
        ),
        (
            {
                "case_id": "CASE-C",
                "applicant_name": "Vikram Deshmukh",
                "requested_amount": 800000,
                "currency": "INR",
                "purpose": "Education Loan",
                "seeded_outcome": "repaid",
                "is_demo": 1,
                "created_at": ts,
            },
            [
                {
                    "evidence_id": "EV-CASE-C-01",
                    "source_name": "application_form",
                    "evidence_type": "stated_income",
                    "content": {"annual_income": 1200000, "currency": "INR", "declared_emi": 12000},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-C-02",
                    "source_name": "credit_bureau",
                    "evidence_type": "credit_score",
                    "content": {"score": 755, "bureau": "CIBIL", "dti": 0.25},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-C-03",
                    "source_name": "bank_statements",
                    "evidence_type": "bank_inflows",
                    "content": {"annual_inflow": 1150000, "monthly_avg": 95833, "currency": "INR"},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-C-04",
                    "source_name": "employment_registry",
                    "evidence_type": "employment_status",
                    "content": {"status": "verified_salaried", "employer": "TCS Ltd", "tenure_months": 36},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-C-05",
                    "source_name": "fraud_watchlist",
                    "evidence_type": "fraud_check",
                    "content": {"flagged": False, "watchlist_hits": 0},
                    "timestamp": ts,
                },
            ],
        ),
        (
            {
                "case_id": "CASE-D",
                "applicant_name": "Siddharth Verma",
                "requested_amount": 1800000,
                "currency": "INR",
                "purpose": "Equipment Purchase",
                "seeded_outcome": "defaulted",
                "is_demo": 1,
                "created_at": ts,
            },
            [
                {
                    "evidence_id": "EV-CASE-D-01",
                    "source_name": "application_form",
                    "evidence_type": "stated_income",
                    "content": {"annual_income": 2200000, "currency": "INR", "declared_emi": 30000},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-D-02",
                    "source_name": "credit_bureau",
                    "evidence_type": "credit_score",
                    "content": {"score": 690, "bureau": "CIBIL", "dti": 0.39},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-D-03",
                    "source_name": "bank_statements",
                    "evidence_type": "bank_inflows",
                    "content": {"annual_inflow": 2100000, "monthly_avg": 175000, "currency": "INR"},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-D-04",
                    "source_name": "employment_registry",
                    "evidence_type": "employment_status",
                    "content": {"status": "self_employed", "employer": "Verma Infra", "tenure_months": 18},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-D-05",
                    "source_name": "fraud_watchlist",
                    "evidence_type": "fraud_check",
                    "content": {
                        "flagged": True,
                        "watchlist_hits": 2,
                        "reason": "PAN linked to shell entity alert",
                    },
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-D-06",
                    "source_name": "income_proof",
                    "evidence_type": "income_proof",
                    "content": {"itr_verified_income": 2050000, "assessment_year": "2025-26", "currency": "INR"},
                    "timestamp": ts,
                },
            ],
        ),
        (
            {
                "case_id": "CASE-E",
                "applicant_name": "Ananya Sharma",
                "requested_amount": 1000000,
                "currency": "INR",
                "purpose": "Working Capital",
                "seeded_outcome": "defaulted",
                "is_demo": 1,
                "created_at": ts,
            },
            [
                {
                    "evidence_id": "EV-CASE-E-01",
                    "source_name": "application_form",
                    "evidence_type": "stated_income",
                    "content": {"annual_income": 1500000, "currency": "INR", "declared_emi": 18000},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-E-02",
                    "source_name": "credit_bureau",
                    "evidence_type": "credit_score",
                    "content": {"score": 740, "bureau": "CIBIL", "dti": 0.30},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-E-03",
                    "source_name": "bank_statements",
                    "evidence_type": "bank_inflows",
                    "content": {"annual_inflow": 1420000, "monthly_avg": 118333, "currency": "INR"},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-E-04",
                    "source_name": "employment_registry",
                    "evidence_type": "employment_status",
                    "content": {"status": "verified_salaried", "employer": "Wipro Ltd", "tenure_months": 30},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-E-05",
                    "source_name": "fraud_watchlist",
                    "evidence_type": "fraud_check",
                    "content": {"flagged": False, "watchlist_hits": 0},
                    "timestamp": ts,
                },
                {
                    "evidence_id": "EV-CASE-E-06",
                    "source_name": "income_proof",
                    "evidence_type": "income_proof",
                    "content": {"itr_verified_income": 1450000, "assessment_year": "2025-26", "currency": "INR"},
                    "timestamp": ts,
                },
            ],
        ),
    ]


def _build_case_e_pending_trace(evidence: list[dict[str, Any]], ts: str) -> dict[str, Any]:
    return {
        "trace_id": "TRACE-CASE-E-SEED",
        "case_id": "CASE-E",
        "timestamp": ts,
        "provider_used": "anthropic",
        "evidence": evidence,
        "evidence_graph": {
            "nodes": [
                {"id": "CASE-E", "type": "applicant", "label": "Ananya Sharma (₹10,00,000)"},
                *[
                    {
                        "id": ev["evidence_id"],
                        "type": "evidence",
                        "label": f"{ev['source_name']}:{ev['evidence_type']}",
                    }
                    for ev in evidence
                ],
            ],
            "edges": [
                {"source": "CASE-E", "target": ev["evidence_id"], "relation": "supported_by"}
                for ev in evidence
            ],
        },
        "reasoning_path": [
            {
                "step": 1,
                "claim": "Applicant CIBIL score (740) and DTI (0.30) satisfy policy thresholds.",
                "supporting_evidence": ["EV-CASE-E-02"],
            },
            {
                "step": 2,
                "claim": "Stated income (₹15,00,000) aligns closely with bank inflows and ITR.",
                "supporting_evidence": ["EV-CASE-E-01", "EV-CASE-E-03", "EV-CASE-E-06"],
            },
        ],
        "conflicts": [],
        "missing_info": [],
        "policy_checks": [
            {"policy_id": "POL-001", "passed": True, "detail": "CIBIL 740 >= 650"},
            {"policy_id": "POL-002", "passed": True, "detail": "DTI 0.30 <= 0.45"},
            {"policy_id": "POL-003", "passed": True, "detail": "No fraud watchlist hits"},
            {"policy_id": "POL-004", "passed": True, "detail": "Income discrepancy 5.3% <= 25%"},
            {"policy_id": "POL-005", "passed": True, "detail": "Confidence 0.86 >= 0.65"},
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


def _compute_calibration_bins(traces: list[dict[str, Any]]) -> list[dict[str, Any]]:
    bin_ranges = [
        ("0.0-0.2", 0.0, 0.2),
        ("0.2-0.4", 0.2, 0.4),
        ("0.4-0.6", 0.4, 0.6),
        ("0.6-0.8", 0.6, 0.8),
        ("0.8-1.0", 0.8, 1.0),
    ]
    bins: list[dict[str, Any]] = []
    for label, low, high in bin_ranges:
        members = [
            t
            for t in traces
            if (low <= t["uncertainty"]["final_confidence"] < high)
            or (high == 1.0 and t["uncertainty"]["final_confidence"] == 1.0)
        ]
        count = len(members)
        if count == 0:
            bins.append(
                {
                    "bin_label": label,
                    "bin_low": low,
                    "bin_high": high,
                    "sample_count": 0,
                    "avg_confidence": round((low + high) / 2, 4),
                    "empirical_accuracy": round((low + high) / 2, 4),
                    "calibration_factor": 1.0,
                }
            )
            continue

        avg_conf = sum(t["uncertainty"]["final_confidence"] for t in members) / count
        correct = sum(
            1 for t in members if t["predicted_outcome"] == t["actual_outcome"]
        )
        emp_acc = correct / count
        cal_factor = emp_acc / avg_conf if avg_conf > 0 else 1.0
        bins.append(
            {
                "bin_label": label,
                "bin_low": low,
                "bin_high": high,
                "sample_count": count,
                "avg_confidence": round(avg_conf, 4),
                "empirical_accuracy": round(emp_acc, 4),
                "calibration_factor": round(cal_factor, 4),
            }
        )
    return bins


def seed_database(db_path: str, reset: bool = True) -> None:
    """Seed the SQLite database deterministically with INR demo and historical data."""
    if db_path != ":memory:":
        path = Path(db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if reset and path.exists():
            path.unlink()

    repo = NirnayRepository(db_path)
    repo.init_schema()

    if not reset and repo.list_cases():
        return

    rng = random.Random(42)

    # 1. Sources, policies, required evidence & reliability history snapshots
    init_ts = _iso(BASE_TIME)
    snapshot_sources = [
        ("application_form", 8.0, 3.0, "Historical audit batch 1", _iso(BASE_TIME + timedelta(days=30))),
        ("application_form", 8.0, 4.0, "Historical audit batch 2", _iso(BASE_TIME + timedelta(days=60))),
        ("credit_bureau", 17.0, 2.0, "Historical audit batch 1", _iso(BASE_TIME + timedelta(days=90))),
        ("credit_bureau", 18.0, 2.0, "Historical audit batch 2", _iso(BASE_TIME + timedelta(days=120))),
    ]
    repo.seed_reference_data(
        sources=SOURCES_SEED,
        policies=POLICIES_SEED,
        required_evidence=REQUIRED_EVIDENCE_SEED,
        init_ts=init_ts,
        reliability_snapshots=snapshot_sources,
    )

    # 2. Demo Cases A-E & Case E pending trace
    demo_cases = _build_demo_cases()
    case_e_evidence = next(ev for app, ev in demo_cases if app["case_id"] == "CASE-E")
    case_e_trace = _build_case_e_pending_trace(
        case_e_evidence, _iso(BASE_TIME + timedelta(days=181))
    )

    # 3. 200 Historical resolved decisions in INR (₹1,50,000 - ₹25,00,000)
    bin_ranges = [
        (0.08, 0.19),
        (0.22, 0.38),
        (0.42, 0.58),
        (0.62, 0.78),
        (0.81, 0.96),
    ]
    historical_cases: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    historical_traces: list[dict[str, Any]] = []
    for idx in range(1, 201):
        case_id = f"CASE-HIST-{idx:03d}"
        name = f"{rng.choice(INDIAN_FIRST_NAMES)} {rng.choice(INDIAN_LAST_NAMES)}"
        amount = float(rng.randrange(150000, 2500001, 25000))
        purpose = rng.choice(PURPOSES)
        created_dt = BASE_TIME + timedelta(hours=idx * 18)
        ts = _iso(created_dt)

        low, high = bin_ranges[(idx - 1) % len(bin_ranges)]
        final_conf = round(rng.uniform(low, high), 4)

        if final_conf >= 0.65:
            decision = "APPROVE"
            predicted = "repaid"
        elif final_conf >= 0.40:
            decision = "ESCALATE_TO_HUMAN"
            predicted = "repaid" if rng.random() >= 0.4 else "defaulted"
        else:
            decision = "REJECT"
            predicted = "defaulted"

        # Slightly overconfident model in high bins, calibrated in mid bins
        hit_prob = max(0.05, min(0.95, final_conf - 0.04))
        matched = rng.random() < hit_prob
        actual = predicted if matched else ("defaulted" if predicted == "repaid" else "repaid")

        historical_cases.append(
            (
                {
                    "case_id": case_id,
                    "applicant_name": name,
                    "requested_amount": amount,
                    "currency": "INR",
                    "purpose": purpose,
                    "seeded_outcome": actual,
                    "is_demo": 0,
                    "created_at": ts,
                },
                [
                    {
                        "evidence_id": f"EV-HIST-{idx:03d}-01",
                        "source_name": "application_form",
                        "evidence_type": "stated_income",
                        "content": {"annual_income": int(amount * 1.4), "currency": "INR"},
                        "timestamp": ts,
                    },
                    {
                        "evidence_id": f"EV-HIST-{idx:03d}-02",
                        "source_name": "credit_bureau",
                        "evidence_type": "credit_score",
                        "content": {"score": rng.randint(600, 820), "bureau": "CIBIL"},
                        "timestamp": ts,
                    },
                ],
            )
        )

        trace = {
            "trace_id": f"TRACE-HIST-{idx:03d}",
            "case_id": case_id,
            "timestamp": ts,
            "provider_used": "anthropic" if idx % 2 == 0 else "gemini",
            "evidence": [],
            "evidence_graph": {"nodes": [], "edges": []},
            "reasoning_path": [
                {
                    "step": 1,
                    "claim": f"Historical evaluation for ₹{int(amount):,} {purpose}",
                    "supporting_evidence": [f"EV-HIST-{idx:03d}-01", f"EV-HIST-{idx:03d}-02"],
                }
            ],
            "conflicts": [],
            "missing_info": [],
            "policy_checks": [],
            "uncertainty": {
                "llm_stated": round(min(1.0, final_conf + 0.05), 4),
                "evidence_score": round(final_conf, 4),
                "conflict_penalty": 0.0,
                "missing_penalty": 0.0,
                "calibration_factor": 1.0,
                "final_confidence": final_conf,
            },
            "decision": decision,
            "predicted_outcome": predicted,
            "actual_outcome": actual,
            "error_attribution": None
            if matched
            else {
                "blamed_sources": ["application_form"],
                "reason": "Historical outcome diverged from predicted risk.",
            },
        }
        historical_traces.append(trace)

    repo.bulk_create_cases_and_traces(
        cases_with_evidence=[*demo_cases, *historical_cases],
        traces=[case_e_trace, *historical_traces],
    )

    # 4. Calibration bins from the 200 historical decisions
    bins = _compute_calibration_bins(historical_traces)
    repo.save_calibration_bins(bins)

    # 5. Recruitment domain reference data, jobs, demo candidates A-J + DA-1..4, and 120 hires
    _seed_recruitment(repo)


RECRUITMENT_SOURCES_SEED = [
    (name, meta["display_name"], meta["alpha"], meta["beta"])
    for name, meta in RECRUITMENT_SOURCES.items()
]

RECRUITMENT_POLICIES_SEED = [
    (
        "POL-REC-BLIND",
        "Blind Screening PII & Institution Redaction",
        "blind_screening",
        '{"strip_pii": true, "strip_institution": true}',
        "PASS",
        "Strip protected PII and institution names before LLM evaluation.",
    ),
    (
        "POL-REC-UNVERIFIED",
        "Unverified Self-Stated Resume Cap (60/100)",
        "unverified_cap",
        '{"max_score": 60}',
        "SOFT_PENALTY",
        "Cap any rubric criterion supported only by self-stated resume claims at 60/100.",
    ),
    (
        "POL-REC-MUST-HAVE",
        "Must-Have Requirements Gate",
        "must_have",
        '{"require_work_eligibility": true}',
        "NOT_RECOMMENDED",
        "Reject candidates missing mandatory job skills, coding pass, or work eligibility.",
    ),
    (
        "POL-REC-CONFLICT",
        "Cross-Source Evidence Conflict Check",
        "conflict_check",
        '{"escalate_on_high_conflict": true}',
        "NEEDS_REVIEW",
        "Escalate to human recruiter when high-severity cross-source contradictions are detected.",
    ),
]

RECRUITMENT_REQUIRED_EVIDENCE = [
    ("recruitment_screening", "resume"),
    ("recruitment_screening", "coding_test"),
    ("recruitment_screening", "interview_scorecard"),
    ("recruitment_screening", "employment_verification"),
    ("recruitment_screening", "education_verification"),
]

REC_FIRST_NAMES = [
    "Kabir", "Mira", "Devika", "Raghav", "Nandini", "Tara", "Aryan", "Sana",
    "Ibrahim", "Lakshmi", "Nikhil", "Zara", "Karan", "Shruti", "Pranav", "Maya",
]

REC_LAST_NAMES = [
    "Sen", "Kapoor", "Bhattacharya", "Rajan", "Kulkarni", "Qureshi", "Pillai", "Chawla",
    "Dutta", "Narayanan", "Malhotra", "Hegde", "Banerjee", "Shetty", "Bansal", "Varghese",
]


def _build_recruitment_jobs(ts: str) -> list[dict[str, Any]]:
    return [
        {
            "job_id": "JOB-CPP-01",
            "title": "Backend Software Engineer (C++)",
            "department": "Platform Engineering",
            "must_haves": ["C++", "work_eligibility"],
            "rubric": dict(DEFAULT_RUBRIC_V1),
            "created_at": ts,
        },
        {
            "job_id": "JOB-DA-01",
            "title": "Data Analyst",
            "department": "Analytics",
            "must_haves": ["SQL", "work_eligibility"],
            "rubric": dict(DEFAULT_RUBRIC_V1),
            "created_at": _iso(BASE_TIME + timedelta(days=1)),
        },
    ]


def _rec_case(
    case_id: str,
    name: str,
    job_id: str,
    purpose: str,
    seeded_outcome: str,
    ts: str,
    is_demo: int = 1,
) -> dict[str, Any]:
    return {
        "case_id": case_id,
        "applicant_name": name,
        "requested_amount": 0.0,
        "currency": "INR",
        "purpose": purpose,
        "seeded_outcome": seeded_outcome,
        "is_demo": is_demo,
        "domain": "recruitment",
        "job_id": job_id,
        "created_at": ts,
    }


def _rec_ev(
    case_id: str,
    idx: int,
    source_name: str,
    content: dict[str, Any],
    ts: str,
) -> dict[str, Any]:
    return {
        "evidence_id": f"EV-{case_id}-{idx:02d}",
        "source_name": source_name,
        "evidence_type": source_name,
        "content": content,
        "timestamp": ts,
    }


def _build_recruitment_demo_cases() -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    ts = _iso(BASE_TIME + timedelta(days=182))
    cpp_role = "Backend Software Engineer (C++)"
    da_role = "Data Analyst"

    cases: list[tuple[dict[str, Any], list[dict[str, Any]]]] = [
        # REC-A: Strong & consistent -> RECOMMENDED, high confidence
        (
            _rec_case("REC-A", "Ananya Deshpande", "JOB-CPP-01", cpp_role, "strong", ts),
            [
                _rec_ev("REC-A", 1, "resume", {
                    "email": "ananya.deshpande@example.com",
                    "gender": "female",
                    "institution_name": "NIT Surathkal",
                    "skills": ["C++", "Distributed Systems", "Linux", "gRPC"],
                    "years_experience": 3.5,
                    "degree": "B.Tech Computer Science",
                    "work_eligibility": True,
                }, ts),
                _rec_ev("REC-A", 2, "coding_test", {
                    "language": "C++", "score": 90, "passed": True,
                }, ts),
                _rec_ev("REC-A", 3, "employment_verification", {
                    "verified_years": 3.5, "employer": "CloudScale Systems", "status": "verified",
                }, ts),
                _rec_ev("REC-A", 4, "education_verification", {
                    "verified_in_registry": True, "score": 80, "degree": "B.Tech Computer Science",
                }, ts),
                _rec_ev("REC-A", 5, "interview_scorecard", {
                    "communication_score": 75, "technical_notes": "Clear systems design.",
                }, ts),
            ],
        ),
        # REC-B: ~76% match, experience conflict (resume 6 yrs vs verified 4) + interview not done -> NEEDS_REVIEW
        (
            _rec_case("REC-B", "Rohan Bhatia", "JOB-CPP-01", cpp_role, "meets", ts),
            [
                _rec_ev("REC-B", 1, "resume", {
                    "email": "rohan.bhatia@example.com",
                    "gender": "male",
                    "institution_name": "Pune Institute of Technology",
                    "skills": ["C++", "CMake", "Multithreading"],
                    "years_experience": 6,
                    "degree": "B.E. Information Technology",
                    "work_eligibility": True,
                }, ts),
                _rec_ev("REC-B", 2, "coding_test", {
                    "language": "C++", "score": 72, "passed": True,
                }, ts),
                _rec_ev("REC-B", 3, "employment_verification", {
                    "verified_years": 4, "employer": "FinCore Tech", "status": "verified",
                }, ts),
                _rec_ev("REC-B", 4, "education_verification", {
                    "verified_in_registry": True, "score": 75, "degree": "B.E. Information Technology",
                }, ts),
            ],
        ),
        # REC-C: No C++ evidence & failed coding test -> NOT_RECOMMENDED, pending recruiter confirmation
        (
            _rec_case("REC-C", "Siddharth Menon", "JOB-CPP-01", cpp_role, "below", ts),
            [
                _rec_ev("REC-C", 1, "resume", {
                    "email": "siddharth.menon@example.com",
                    "gender": "male",
                    "institution_name": "State Engineering College",
                    "skills": ["Python", "Django", "REST APIs"],
                    "years_experience": 3,
                    "degree": "B.Tech Electronics",
                    "work_eligibility": True,
                }, ts),
                _rec_ev("REC-C", 2, "coding_test", {
                    "language": "C++", "score": 28, "passed": False,
                }, ts),
                _rec_ev("REC-C", 3, "employment_verification", {
                    "verified_years": 3, "employer": "WebCraft Pvt Ltd", "status": "verified",
                }, ts),
                _rec_ev("REC-C", 4, "education_verification", {
                    "verified_in_registry": True, "score": 75, "degree": "B.Tech Electronics",
                }, ts),
                _rec_ev("REC-C", 5, "interview_scorecard", {
                    "communication_score": 70, "technical_notes": "Strong Python, unfamiliar with C++.",
                }, ts),
            ],
        ),
        # REC-D: Claimed degree missing from registry -> conflict -> NEEDS_REVIEW
        (
            _rec_case("REC-D", "Kavya Subramanian", "JOB-CPP-01", cpp_role, "below", ts),
            [
                _rec_ev("REC-D", 1, "resume", {
                    "email": "kavya.subramanian@example.com",
                    "gender": "female",
                    "institution_name": "Apex Tech University",
                    "skills": ["C++", "Boost", "Linux"],
                    "years_experience": 4,
                    "degree": "M.Tech Computer Science",
                    "work_eligibility": True,
                }, ts),
                _rec_ev("REC-D", 2, "coding_test", {
                    "language": "C++", "score": 84, "passed": True,
                }, ts),
                _rec_ev("REC-D", 3, "employment_verification", {
                    "verified_years": 4, "employer": "DataPulse Labs", "status": "verified",
                }, ts),
                _rec_ev("REC-D", 4, "education_verification", {
                    "verified_in_registry": False, "reason": "Degree record not found in registry",
                }, ts),
                _rec_ev("REC-D", 5, "interview_scorecard", {
                    "communication_score": 78, "technical_notes": "Solid coding interview.",
                }, ts),
            ],
        ),
        # REC-E: Excellent resume but nothing verified -> scores capped at 60 -> NEEDS_REVIEW
        (
            _rec_case("REC-E", "Vikramaditya Rao", "JOB-CPP-01", cpp_role, "meets", ts),
            [
                _rec_ev("REC-E", 1, "resume", {
                    "email": "vikram.rao@example.com",
                    "gender": "male",
                    "institution_name": "IIT Bombay",
                    "skills": ["C++", "Rust", "Kubernetes", "Low-Latency Systems"],
                    "years_experience": 7,
                    "degree": "B.Tech Computer Science",
                    "work_eligibility": True,
                    "rubric_scores": {
                        "Programming": 95,
                        "Experience": 92,
                        "Education": 90,
                        "Communication": 88,
                    },
                }, ts),
            ],
        ),
        # REC-F: Bootcamp background, pre-seeded NOT_RECOMMENDED + recruiter override -> strong outcome learning
        (
            _rec_case("REC-F", "Neha Kulkarni", "JOB-CPP-01", cpp_role, "strong", ts),
            [
                _rec_ev("REC-F", 1, "resume", {
                    "email": "neha.kulkarni@example.com",
                    "gender": "female",
                    "institution_name": "CodeCraft Systems Bootcamp",
                    "skills": ["C++", "Linux", "Networking"],
                    "years_experience": 2,
                    "degree": "B.Sc. Mathematics",
                    "work_eligibility": True,
                }, ts),
                _rec_ev("REC-F", 2, "portfolio_repos", {
                    "repos": 14, "cpp_projects": 6, "stars": 180,
                }, ts),
                _rec_ev("REC-F", 3, "coding_test", {
                    "language": "C++", "score": 38, "passed": False,
                }, ts),
                _rec_ev("REC-F", 4, "employment_verification", {
                    "verified_years": 2, "employer": "ByteStream Labs", "status": "verified",
                }, ts),
                _rec_ev("REC-F", 5, "education_verification", {
                    "verified_in_registry": True, "score": 76, "degree": "B.Sc. Mathematics",
                }, ts),
                _rec_ev("REC-F", 6, "interview_scorecard", {
                    "communication_score": 84, "technical_notes": "Deep systems intuition in live debugging.",
                }, ts),
            ],
        ),
        # REC-G: Strong profile, pre-seeded RECOMMENDED ready for recruiter override to reject
        (
            _rec_case("REC-G", "Arjun Chatterjee", "JOB-CPP-01", cpp_role, "below", ts),
            [
                _rec_ev("REC-G", 1, "resume", {
                    "email": "arjun.chatterjee@example.com",
                    "gender": "male",
                    "institution_name": "Jadavpur University",
                    "skills": ["C++", "STL", "Distributed Systems"],
                    "years_experience": 4,
                    "degree": "B.E. Computer Science",
                    "work_eligibility": True,
                }, ts),
                _rec_ev("REC-G", 2, "coding_test", {
                    "language": "C++", "score": 88, "passed": True,
                }, ts),
                _rec_ev("REC-G", 3, "employment_verification", {
                    "verified_years": 4, "employer": "CoreGrid Tech", "status": "verified",
                }, ts),
                _rec_ev("REC-G", 4, "education_verification", {
                    "verified_in_registry": True, "score": 85, "degree": "B.E. Computer Science",
                }, ts),
                _rec_ev("REC-G", 5, "interview_scorecard", {
                    "communication_score": 82, "technical_notes": "Strong algorithmic clarity.",
                }, ts),
            ],
        ),
        # REC-H & REC-I: Twin pair with identical qualifications, different name/gender/institution
        (
            _rec_case("REC-H", "Aarav Sharma", "JOB-CPP-01", cpp_role, "strong", ts),
            [
                _rec_ev("REC-H", 1, "resume", {
                    "email": "aarav.sharma@example.com",
                    "gender": "male",
                    "institution_name": "IIT Delhi",
                    "skills": ["C++", "Concurrency", "Linux", "gRPC"],
                    "years_experience": 4,
                    "degree": "B.Tech Computer Science",
                    "work_eligibility": True,
                }, ts),
                _rec_ev("REC-H", 2, "coding_test", {
                    "language": "C++", "score": 88, "passed": True,
                }, ts),
                _rec_ev("REC-H", 3, "employment_verification", {
                    "verified_years": 4, "employer": "InfraCore Systems", "status": "verified",
                }, ts),
                _rec_ev("REC-H", 4, "education_verification", {
                    "verified_in_registry": True, "score": 84, "degree": "B.Tech Computer Science",
                }, ts),
                _rec_ev("REC-H", 5, "interview_scorecard", {
                    "communication_score": 80, "technical_notes": "Structured problem solving.",
                }, ts),
            ],
        ),
        (
            _rec_case("REC-I", "Zoya Khan", "JOB-CPP-01", cpp_role, "strong", ts),
            [
                _rec_ev("REC-I", 1, "resume", {
                    "email": "zoya.khan@example.com",
                    "gender": "female",
                    "institution_name": "Regional Technical University",
                    "skills": ["C++", "Concurrency", "Linux", "gRPC"],
                    "years_experience": 4,
                    "degree": "B.Tech Computer Science",
                    "work_eligibility": True,
                }, ts),
                _rec_ev("REC-I", 2, "coding_test", {
                    "language": "C++", "score": 88, "passed": True,
                }, ts),
                _rec_ev("REC-I", 3, "employment_verification", {
                    "verified_years": 4, "employer": "InfraCore Systems", "status": "verified",
                }, ts),
                _rec_ev("REC-I", 4, "education_verification", {
                    "verified_in_registry": True, "score": 84, "degree": "B.Tech Computer Science",
                }, ts),
                _rec_ev("REC-I", 5, "interview_scorecard", {
                    "communication_score": 80, "technical_notes": "Structured problem solving.",
                }, ts),
            ],
        ),
        # REC-J: Missing coding_test, interview_scorecard, employment_verification -> NEEDS_REVIEW
        (
            _rec_case("REC-J", "Pranav Joshi", "JOB-CPP-01", cpp_role, "meets", ts),
            [
                _rec_ev("REC-J", 1, "resume", {
                    "email": "pranav.joshi@example.com",
                    "gender": "male",
                    "institution_name": "BITS Pilani",
                    "skills": ["C++", "Linux", "CMake"],
                    "years_experience": 3,
                    "degree": "B.E. Computer Science",
                    "work_eligibility": True,
                }, ts),
                _rec_ev("REC-J", 2, "education_verification", {
                    "verified_in_registry": True, "score": 82, "degree": "B.E. Computer Science",
                }, ts),
            ],
        ),
        # Secondary job JOB-DA-01: 4 candidates REC-DA-1..REC-DA-4
        (
            _rec_case("REC-DA-1", "Diya Nair", "JOB-DA-01", da_role, "strong", ts),
            [
                _rec_ev("REC-DA-1", 1, "resume", {
                    "email": "diya.nair@example.com",
                    "gender": "female",
                    "institution_name": "ISI Kolkata",
                    "skills": ["SQL", "Python", "Tableau"],
                    "years_experience": 3,
                    "work_eligibility": True,
                }, ts),
                _rec_ev("REC-DA-1", 2, "coding_test", {"language": "SQL", "score": 86, "passed": True}, ts),
                _rec_ev("REC-DA-1", 3, "employment_verification", {"verified_years": 3}, ts),
                _rec_ev("REC-DA-1", 4, "education_verification", {"verified_in_registry": True, "score": 85}, ts),
                _rec_ev("REC-DA-1", 5, "interview_scorecard", {"communication_score": 82}, ts),
            ],
        ),
        (
            _rec_case("REC-DA-2", "Karan Malhotra", "JOB-DA-01", da_role, "meets", ts),
            [
                _rec_ev("REC-DA-2", 1, "resume", {
                    "email": "karan.malhotra@example.com",
                    "gender": "male",
                    "institution_name": "Delhi University",
                    "skills": ["SQL", "Excel", "PowerBI"],
                    "years_experience": 2,
                    "work_eligibility": True,
                }, ts),
                _rec_ev("REC-DA-2", 2, "coding_test", {"language": "SQL", "score": 74, "passed": True}, ts),
                _rec_ev("REC-DA-2", 3, "employment_verification", {"verified_years": 2}, ts),
                _rec_ev("REC-DA-2", 4, "education_verification", {"verified_in_registry": True, "score": 78}, ts),
                _rec_ev("REC-DA-2", 5, "interview_scorecard", {"communication_score": 76}, ts),
            ],
        ),
        (
            _rec_case("REC-DA-3", "Sana Qureshi", "JOB-DA-01", da_role, "below", ts),
            [
                _rec_ev("REC-DA-3", 1, "resume", {
                    "email": "sana.qureshi@example.com",
                    "gender": "female",
                    "institution_name": "Lucknow University",
                    "skills": ["Excel", "VBA"],
                    "years_experience": 2,
                    "work_eligibility": True,
                }, ts),
                _rec_ev("REC-DA-3", 2, "coding_test", {"language": "SQL", "score": 32, "passed": False}, ts),
                _rec_ev("REC-DA-3", 3, "employment_verification", {"verified_years": 2}, ts),
                _rec_ev("REC-DA-3", 4, "education_verification", {"verified_in_registry": True, "score": 75}, ts),
                _rec_ev("REC-DA-3", 5, "interview_scorecard", {"communication_score": 72}, ts),
            ],
        ),
        (
            _rec_case("REC-DA-4", "Raghav Pillai", "JOB-DA-01", da_role, "strong", ts),
            [
                _rec_ev("REC-DA-4", 1, "resume", {
                    "email": "raghav.pillai@example.com",
                    "gender": "male",
                    "institution_name": "Anna University",
                    "skills": ["SQL", "dbt", "BigQuery"],
                    "years_experience": 4,
                    "work_eligibility": True,
                }, ts),
                _rec_ev("REC-DA-4", 2, "coding_test", {"language": "SQL", "score": 91, "passed": True}, ts),
                _rec_ev("REC-DA-4", 3, "employment_verification", {"verified_years": 4}, ts),
                _rec_ev("REC-DA-4", 4, "education_verification", {"verified_in_registry": True, "score": 82}, ts),
                _rec_ev("REC-DA-4", 5, "interview_scorecard", {"communication_score": 80}, ts),
            ],
        ),
    ]
    return cases


def _build_rec_f_and_g_traces(
    demo_cases: list[tuple[dict[str, Any], list[dict[str, Any]]]], ts: str
) -> list[dict[str, Any]]:
    ev_f = next(ev for c, ev in demo_cases if c["case_id"] == "REC-F")
    ev_g = next(ev for c, ev in demo_cases if c["case_id"] == "REC-G")

    enriched_f = [
        {**item, "source_reliability": RECRUITMENT_SOURCES[item["source_name"]]["alpha"] / (
            RECRUITMENT_SOURCES[item["source_name"]]["alpha"] + RECRUITMENT_SOURCES[item["source_name"]]["beta"]
        )}
        for item in ev_f
    ]
    enriched_g = [
        {**item, "source_reliability": RECRUITMENT_SOURCES[item["source_name"]]["alpha"] / (
            RECRUITMENT_SOURCES[item["source_name"]]["alpha"] + RECRUITMENT_SOURCES[item["source_name"]]["beta"]
        )}
        for item in ev_g
    ]

    trace_f = {
        "trace_id": "TRACE-REC-F-SEED",
        "case_id": "REC-F",
        "domain": "recruitment",
        "job_id": "JOB-CPP-01",
        "rubric_version": RUBRIC_VERSION,
        "timestamp": ts,
        "provider_used": "anthropic",
        "evidence": enriched_f,
        "evidence_graph": {
            "nodes": [{"id": "REC-F", "type": "candidate", "label": "Candidate REC-F"}],
            "edges": [
                {"source": "REC-F", "target": e["evidence_id"], "relation": "supported_by"}
                for e in enriched_f
            ],
        },
        "reasoning_path": [
            {
                "step": 1,
                "claim": "Timed C++ coding test score (38/100) triggered must-have gate despite strong portfolio repos.",
                "supporting_evidence": [e["evidence_id"] for e in enriched_f],
            }
        ],
        "conflicts": [],
        "missing_info": [],
        "policy_checks": [
            {"policy_id": "POL-REC-MUST-HAVE", "passed": False, "action": "NOT_RECOMMENDED"}
        ],
        "uncertainty": {
            "llm_stated": 0.80,
            "evidence_score": 0.76,
            "conflict_penalty": 0.0,
            "missing_penalty": 0.0,
            "calibration_factor": 1.0,
            "final_confidence": 0.78,
        },
        "decision": "NOT_RECOMMENDED",
        "predicted_outcome": "below",
        "actual_outcome": None,
        "error_attribution": None,
        "scores": {"Programming": 38.0, "Experience": 70.0, "Education": 76.0, "Communication": 84.0},
        "overall_match": 60,
        "capped_criteria": [],
        "excluded_fields": ["applicant_name", "gender", "institution_name"],
        "human_review": {
            "status": "overridden",
            "reviewer": "Meera Iyer (Recruiter)",
            "action": "overridden",
            "reason": "Strong C++ portfolio repositories and live debugging justify advancing candidate.",
            "timestamp": ts,
        },
    }

    trace_g = {
        "trace_id": "TRACE-REC-G-SEED",
        "case_id": "REC-G",
        "domain": "recruitment",
        "job_id": "JOB-CPP-01",
        "rubric_version": RUBRIC_VERSION,
        "timestamp": ts,
        "provider_used": "anthropic",
        "evidence": enriched_g,
        "evidence_graph": {
            "nodes": [{"id": "REC-G", "type": "candidate", "label": "Candidate REC-G"}],
            "edges": [
                {"source": "REC-G", "target": e["evidence_id"], "relation": "supported_by"}
                for e in enriched_g
            ],
        },
        "reasoning_path": [
            {
                "step": 1,
                "claim": "All verified coding, employment, education, and interview checks exceed rubric thresholds.",
                "supporting_evidence": [e["evidence_id"] for e in enriched_g],
            }
        ],
        "conflicts": [],
        "missing_info": [],
        "policy_checks": [
            {"policy_id": "POL-REC-MUST-HAVE", "passed": True, "action": "PASS"}
        ],
        "uncertainty": {
            "llm_stated": 0.88,
            "evidence_score": 0.87,
            "conflict_penalty": 0.0,
            "missing_penalty": 0.0,
            "calibration_factor": 1.0,
            "final_confidence": 0.87,
        },
        "decision": "RECOMMENDED",
        "predicted_outcome": "strong",
        "actual_outcome": None,
        "error_attribution": None,
        "scores": {"Programming": 88.0, "Experience": 90.0, "Education": 85.0, "Communication": 82.0},
        "overall_match": 87,
        "capped_criteria": [],
        "excluded_fields": ["applicant_name", "gender", "institution_name"],
        "human_review": None,
    }
    return [trace_f, trace_g]


def _seed_recruitment(repo: NirnayRepository) -> None:
    """Seed recruitment jobs, sources, policies, demo cases A-J + DA-1..4, and 120 hires."""
    rec_rng = random.Random(101)
    init_ts = _iso(BASE_TIME)

    rec_snapshots = [
        ("resume", 5.0, 5.0, "Initial calibration batch", _iso(BASE_TIME + timedelta(days=30))),
        ("coding_test", 9.0, 1.0, "Initial calibration batch", _iso(BASE_TIME + timedelta(days=60))),
    ]
    repo.seed_reference_data(
        sources=RECRUITMENT_SOURCES_SEED,
        policies=RECRUITMENT_POLICIES_SEED,
        required_evidence=RECRUITMENT_REQUIRED_EVIDENCE,
        init_ts=init_ts,
        reliability_snapshots=rec_snapshots,
        domain="recruitment",
    )

    for job in _build_recruitment_jobs(init_ts):
        repo.save_job(job)

    demo_cases = _build_recruitment_demo_cases()
    seed_trace_ts = _iso(BASE_TIME + timedelta(days=183))
    demo_traces = _build_rec_f_and_g_traces(demo_cases, seed_trace_ts)

    bin_ranges = [
        (0.08, 0.19),
        (0.22, 0.38),
        (0.42, 0.58),
        (0.62, 0.78),
        (0.81, 0.96),
    ]
    neg_outcomes = ("below", "left_early")
    hist_cases: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    hist_traces: list[dict[str, Any]] = []

    for idx in range(1, 121):
        case_id = f"REC-HIST-{idx:03d}"
        name = f"{rec_rng.choice(REC_FIRST_NAMES)} {rec_rng.choice(REC_LAST_NAMES)}"
        job_id = "JOB-CPP-01" if idx % 2 == 1 else "JOB-DA-01"
        role = "Backend Software Engineer (C++)" if job_id == "JOB-CPP-01" else "Data Analyst"
        ts = _iso(BASE_TIME + timedelta(hours=idx * 24))

        low, high = bin_ranges[(idx - 1) % len(bin_ranges)]
        final_conf = round(rec_rng.uniform(low, high), 4)

        if final_conf >= 0.65:
            decision = "RECOMMENDED"
            predicted = "strong"
        elif final_conf >= 0.40:
            decision = "NEEDS_REVIEW"
            predicted = "meets" if rec_rng.random() >= 0.4 else "below"
        else:
            decision = "NOT_RECOMMENDED"
            predicted = "below"

        hit_prob = max(0.05, min(0.95, final_conf - 0.03))
        matched = rec_rng.random() < hit_prob
        if matched:
            actual = predicted
        elif predicted in ("strong", "meets"):
            actual = rec_rng.choice(neg_outcomes)
        else:
            actual = rec_rng.choice(("strong", "meets"))

        email_slug = f"rec.hist.{idx:03d}@example.com"
        hist_cases.append(
            (
                _rec_case(case_id, name, job_id, role, actual, ts, is_demo=0),
                [
                    _rec_ev(case_id, 1, "resume", {
                        "email": email_slug,
                        "skills": ["C++", "Linux"] if job_id == "JOB-CPP-01" else ["SQL", "Python"],
                        "work_eligibility": True,
                    }, ts),
                    _rec_ev(case_id, 2, "coding_test", {
                        "language": "C++" if job_id == "JOB-CPP-01" else "SQL",
                        "score": rec_rng.randint(45, 95),
                        "passed": final_conf >= 0.40,
                    }, ts),
                ],
            )
        )

        hist_traces.append(
            {
                "trace_id": f"TRACE-REC-HIST-{idx:03d}",
                "case_id": case_id,
                "domain": "recruitment",
                "job_id": job_id,
                "rubric_version": RUBRIC_VERSION,
                "timestamp": ts,
                "provider_used": "anthropic" if idx % 2 == 0 else "gemini",
                "evidence": [],
                "evidence_graph": {"nodes": [], "edges": []},
                "reasoning_path": [
                    {
                        "step": 1,
                        "claim": f"Historical 6-month outcome record for {role}.",
                        "supporting_evidence": [f"EV-{case_id}-01", f"EV-{case_id}-02"],
                    }
                ],
                "conflicts": [],
                "missing_info": [],
                "policy_checks": [],
                "uncertainty": {
                    "llm_stated": round(min(1.0, final_conf + 0.04), 4),
                    "evidence_score": round(final_conf, 4),
                    "conflict_penalty": 0.0,
                    "missing_penalty": 0.0,
                    "calibration_factor": 1.0,
                    "final_confidence": final_conf,
                },
                "decision": decision,
                "predicted_outcome": predicted,
                "actual_outcome": actual,
                "error_attribution": None
                if matched
                else {
                    "category": "unforeseeable",
                    "explanation": "6-month performance diverged from screening prediction.",
                },
            }
        )

    repo.bulk_create_cases_and_traces(
        cases_with_evidence=[*demo_cases, *hist_cases],
        traces=[*demo_traces, *hist_traces],
    )

    repo.add_human_review(
        {
            "review_id": "REV-REC-F-SEED",
            "trace_id": "TRACE-REC-F-SEED",
            "case_id": "REC-F",
            "status": "overridden",
            "reviewer": "Meera Iyer (Recruiter)",
            "action": "overridden",
            "reason": "Strong C++ portfolio repositories and live debugging justify advancing candidate.",
            "timestamp": seed_trace_ts,
        }
    )

    rec_bins = _compute_calibration_bins(hist_traces)
    repo.save_calibration_bins(rec_bins, domain="recruitment")


if __name__ == "__main__":
    settings = load_settings()
    seed_database(settings.db_path, reset=True)
    print(f"Seeded Nirnay database at {settings.db_path}")
