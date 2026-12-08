"""Tests for DomainPack abstraction, LoansPack registration, DEFAULT_DOMAIN, and additive schema."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.config import load_settings
from src.db.repository import NirnayRepository
from src.domains import (
    DomainPack,
    LoansPack,
    get_domain_pack,
    list_domain_packs,
    register_domain_pack,
)
from src.engine.trace import build_and_validate_trace


def test_loans_pack_registered_and_metadata() -> None:
    pack = get_domain_pack("loans")
    assert isinstance(pack, DomainPack)
    assert isinstance(pack, LoansPack)
    assert pack.domain_id == "loans"
    assert pack.display_name == "Loan Underwriting"
    assert pack.decision_type == "loan_application"
    assert pack.positive_outcomes == ("repaid",)
    assert pack.negative_outcomes == ("defaulted",)
    assert pack.valid_outcomes == ("repaid", "defaulted")
    assert pack.decision_labels == {
        "APPROVE": "Approve",
        "REJECT": "Reject",
        "ESCALATE_TO_HUMAN": "Escalate to Human",
    }

    packs = list_domain_packs()
    assert any(p.domain_id == "loans" for p in packs)

    with pytest.raises(KeyError, match="Unknown domain_id"):
        get_domain_pack("nonexistent_domain")


def test_loans_pack_delegation_methods() -> None:
    pack = get_domain_pack("loans")
    case = {"case_id": "C-1", "applicant_name": "Test"}
    evidence = [
        {
            "evidence_id": "EV-1",
            "evidence_type": "stated_income",
            "content": {"annual_income": 1000000},
        }
    ]
    sanitized_case, sanitized_ev, excluded = pack.prepare_for_llm(case, evidence)
    assert sanitized_case == case
    assert sanitized_ev == evidence
    assert excluded == []

    missing = pack.detect_missing_info(evidence, ["stated_income", "income_proof"])
    assert len(missing) == 1
    assert missing[0]["evidence_type"] == "income_proof"

    assert pack.detect_conflicts(evidence) == []

    policy_res = pack.evaluate_policies(evidence, [], "APPROVE")
    assert policy_res["hard_override"] is None
    assert policy_res["soft_penalty"] == 0.0

    action = pack.decide_final_action(
        proposed_decision="APPROVE",
        hard_override=None,
        final_confidence=0.85,
        conflicts=[],
        missing_info=[],
    )
    assert action == "APPROVE"

    extras = pack.build_trace_extras(
        case=case,
        evidence=evidence,
        llm_resp=None,
        policy_result=policy_res,
        excluded_fields=[],
    )
    assert extras == {"domain": "loans"}


def test_register_custom_domain_pack_roundtrip() -> None:
    class DummyPack(DomainPack):
        domain_id = "_test_dummy"
        display_name = "Dummy"
        decision_type = "dummy_decision"
        positive_outcomes = ("pass",)
        negative_outcomes = ("fail",)
        valid_outcomes = ("pass", "fail")
        decision_labels = {"APPROVE": "Pass"}

        def prepare_for_llm(
            self, case: dict[str, Any], evidence: list[dict[str, Any]]
        ) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
            return case, evidence, []

        def detect_conflicts(self, evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
            return []

        def detect_missing_info(
            self, evidence: list[dict[str, Any]], required_types: list[str]
        ) -> list[dict[str, Any]]:
            return []

        def evaluate_policies(
            self,
            evidence: list[dict[str, Any]],
            policies: list[dict[str, Any]],
            proposed_decision: str,
            **kwargs: Any,
        ) -> dict[str, Any]:
            return {"checks": [], "hard_override": None, "soft_penalty": 0.0}

        def decide_final_action(
            self,
            proposed_decision: str,
            hard_override: str | None,
            final_confidence: float,
            conflicts: list[dict[str, Any]],
            missing_info: list[Any],
            threshold: float = 0.65,
            **kwargs: Any,
        ) -> str:
            return proposed_decision

        def attribute_error(
            self, trace: dict[str, Any], actual_outcome: str
        ) -> dict[str, Any] | None:
            return None

        def build_trace_extras(
            self,
            *,
            case: dict[str, Any],
            evidence: list[dict[str, Any]],
            llm_resp: Any,
            policy_result: dict[str, Any],
            excluded_fields: list[str],
        ) -> dict[str, Any]:
            return {"domain": self.domain_id}

    dummy = DummyPack()
    register_domain_pack(dummy)
    assert get_domain_pack("_test_dummy") is dummy


def test_default_domain_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("src.config.load_dotenv", lambda *a, **kw: False)
    monkeypatch.delenv("DEFAULT_DOMAIN", raising=False)
    assert load_settings().default_domain == "loans"

    monkeypatch.setenv("DEFAULT_DOMAIN", "recruitment")
    assert load_settings().default_domain == "recruitment"


@pytest.mark.parametrize(
    "decision",
    ["RECOMMENDED", "NEEDS_REVIEW", "NOT_RECOMMENDED"],
)
def test_trace_schema_accepts_recruitment_decisions_and_extras(decision: str) -> None:
    extras = {
        "domain": "recruitment",
        "job_id": "JOB-ENG-01",
        "documents_evaluated": ["resume", "coding_test"],
        "criteria_used": ["python", "system_design"],
        "scores": {"python": 92.0, "system_design": 85.0},
        "overall_match": 88.5,
        "excluded_fields": ["candidate_name", "gender", "college"],
        "human_review": {
            "status": "CONFIRMED",
            "reviewer": "Hiring Manager",
            "reason": "Strong technical fit",
        },
    }
    trace = build_and_validate_trace(
        case_id="CAND-001",
        provider_used="mock",
        evidence=[],
        evidence_graph={"nodes": [], "edges": []},
        reasoning_path=[],
        conflicts=[],
        missing_info=[],
        policy_checks=[],
        uncertainty={
            "llm_stated": 0.9,
            "evidence_score": 0.88,
            "conflict_penalty": 0.0,
            "missing_penalty": 0.0,
            "calibration_factor": 1.0,
            "final_confidence": 0.88,
        },
        decision=decision,
        predicted_outcome="high_performer",
        actual_outcome=None,
        error_attribution=None,
        extras=extras,
    )
    for key, val in extras.items():
        assert trace[key] == val


def test_repository_additive_tables_and_domain_filters(tmp_path: Path) -> None:
    repo = NirnayRepository(str(tmp_path / "additive.db"))
    repo.init_schema()

    job_id = repo.save_job(
        {
            "job_id": "JOB-01",
            "title": "Senior Backend Engineer",
            "department": "Engineering",
            "must_haves": ["Python", "SQL"],
            "rubric": {"technical": 0.5, "experience": 0.5},
        }
    )
    assert job_id == "JOB-01"
    loaded_job = repo.get_job("JOB-01")
    assert loaded_job is not None
    assert loaded_job["must_haves"] == ["Python", "SQL"]
    assert len(repo.list_jobs()) == 1

    repo.save_llm_cache(
        cache_key="KEY-1",
        response={"proposed_decision": "RECOMMENDED"},
        provider_used="mock",
        model_used="mock-v1",
        rubric_version="v1",
    )
    cached = repo.get_llm_cache("KEY-1")
    assert cached is not None
    assert cached["response"]["proposed_decision"] == "RECOMMENDED"
    assert repo.get_llm_cache("MISSING") is None

    rev_id = repo.add_human_review(
        {
            "trace_id": "TRC-1",
            "case_id": "CAND-1",
            "status": "OVERRIDDEN",
            "reviewer": "Recruiter A",
            "action": "RECOMMENDED",
            "reason": "Portfolio verified",
        }
    )
    assert rev_id.startswith("REV-")
    reviews = repo.get_human_reviews(trace_id="TRC-1")
    assert len(reviews) == 1
    assert reviews[0]["status"] == "OVERRIDDEN"

    repo.save_calibration_bins(
        [
            {
                "bin_label": "0.8-1.0",
                "bin_low": 0.8,
                "bin_high": 1.0,
                "sample_count": 10,
                "avg_confidence": 0.9,
                "empirical_accuracy": 0.9,
                "calibration_factor": 1.0,
            }
        ],
        domain="recruitment",
    )
    assert len(repo.get_calibration_bins(domain="recruitment")) == 1
    assert len(repo.get_calibration_bins(domain="loans")) == 0
