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
    path = Path(db_path)
    if reset and path.exists():
        path.unlink()

    repo = NirnayRepository(db_path)
    repo.init_schema()

    if not reset and repo.list_cases():
        return

    rng = random.Random(42)

    # 1. Sources & initial reliability history
    init_ts = _iso(BASE_TIME)
    with repo._connect() as conn:
        for source_name, display_name, alpha, beta in SOURCES_SEED:
            reliability = round(alpha / (alpha + beta), 6)
            conn.execute(
                """
                INSERT INTO sources (source_name, display_name, alpha, beta, reliability, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (source_name, display_name, alpha, beta, reliability, init_ts),
            )
            conn.execute(
                """
                INSERT INTO reliability_history (
                    source_name, alpha, beta, reliability, reason, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (source_name, alpha, beta, reliability, "Initial Beta prior", init_ts),
            )

        # 2. Policies
        for policy in POLICIES_SEED:
            conn.execute(
                """
                INSERT INTO policies (policy_id, name, rule_type, threshold_json, action, description)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                policy,
            )

        # 3. Required evidence types
        for decision_type, evidence_type in REQUIRED_EVIDENCE_SEED:
            conn.execute(
                """
                INSERT INTO required_evidence (decision_type, evidence_type)
                VALUES (?, ?)
                """,
                (decision_type, evidence_type),
            )

    # 4. Demo Cases A-E
    demo_cases = _build_demo_cases()
    for applicant, evidence_items in demo_cases:
        repo.create_custom_case(applicant, evidence_items)

    # Pre-seeded pending APPROVE trace for CASE-E
    case_e_evidence = repo.get_evidence_for_case("CASE-E")
    case_e_trace = _build_case_e_pending_trace(
        case_e_evidence, _iso(BASE_TIME + timedelta(days=181))
    )
    repo.save_decision_trace(case_e_trace)

    # 5. 200 Historical resolved decisions in INR (₹1,50,000 - ₹25,00,000)
    bin_ranges = [
        (0.08, 0.19),
        (0.22, 0.38),
        (0.42, 0.58),
        (0.62, 0.78),
        (0.81, 0.96),
    ]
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

        repo.create_custom_case(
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
        repo.save_decision_trace(trace)
        historical_traces.append(trace)

    # 6. Calibration bins from the 200 historical decisions
    bins = _compute_calibration_bins(historical_traces)
    repo.save_calibration_bins(bins)

    # 7. Additional deterministic reliability history snapshots for Tab 4 trend chart
    snapshot_sources = [
        ("application_form", 8.0, 3.0, "Historical audit batch 1"),
        ("application_form", 8.0, 4.0, "Historical audit batch 2"),
        ("credit_bureau", 17.0, 2.0, "Historical audit batch 1"),
        ("credit_bureau", 18.0, 2.0, "Historical audit batch 2"),
    ]
    with repo._connect() as conn:
        for offset, (src, a, b, reason) in enumerate(snapshot_sources, start=1):
            rel = round(a / (a + b), 6)
            snap_ts = _iso(BASE_TIME + timedelta(days=offset * 30))
            conn.execute(
                """
                INSERT INTO reliability_history (
                    source_name, alpha, beta, reliability, reason, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (src, a, b, rel, reason, snap_ts),
            )


if __name__ == "__main__":
    settings = load_settings()
    seed_database(settings.db_path, reset=True)
    print(f"Seeded Nirnay database at {settings.db_path}")
