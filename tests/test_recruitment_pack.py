"""TDD tests for RecruitmentPack, blind screening, LLM cache, human reviews, and candidate summary."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import anthropic
import pytest

from src.config import Settings
from src.db.repository import NirnayRepository
from src.domains import get_domain_pack
from src.domains.recruitment import (
    DEFAULT_RUBRIC_V1,
    RECRUITMENT_SOURCES,
    RecruitmentPack,
    apply_unverified_cap,
    build_candidate_summary,
    compute_overall_match,
    render_candidate_summary_html,
)
from src.engine.pipeline import NirnayPipeline
from src.llm import (
    ClaudeProvider,
    GeminiProvider,
    LLMProvider,
    LLMResponse,
    LLMRouter,
    MockProvider,
)
from src.llm.base import build_decision_prompt


def _setup_recruitment_repo(tmp_path: Any) -> NirnayRepository:
    db_path = str(tmp_path / "recruitment.db")
    repo = NirnayRepository(db_path)
    repo.init_schema()
    sources = [
        (name, meta["display_name"], meta["alpha"], meta["beta"])
        for name, meta in RECRUITMENT_SOURCES.items()
    ]
    policies = [
        (
            "POL-REC-MUST-HAVE",
            "Must-Have Requirements",
            "must_have",
            json.dumps({"require_work_eligibility": True}),
            "NOT_RECOMMENDED",
            "Candidate must satisfy all mandatory job requirements.",
        ),
        (
            "POL-REC-UNVERIFIED",
            "Unverified Claim Cap",
            "unverified_cap",
            json.dumps({"max_score": 60}),
            "SOFT_PENALTY",
            "Cap resume-only criteria at 60/100.",
        ),
    ]
    required = [
        ("recruitment_screening", "resume"),
        ("recruitment_screening", "coding_test"),
        ("recruitment_screening", "employment_verification"),
        ("recruitment_screening", "education_verification"),
    ]
    repo.seed_reference_data(
        sources=sources,
        policies=policies,
        required_evidence=required,
        init_ts="2026-12-01T00:00:00Z",
        domain="recruitment",
    )
    return repo


def test_recruitment_pack_registered_and_constants() -> None:
    pack = get_domain_pack("recruitment")
    assert isinstance(pack, RecruitmentPack)
    assert pack.domain_id == "recruitment"
    assert pack.decision_labels == {
        "RECOMMENDED": "Recommended",
        "NEEDS_REVIEW": "Needs Review",
        "NOT_RECOMMENDED": "Not Recommended",
    }
    assert pack.positive_outcomes == ("strong", "meets")
    assert pack.negative_outcomes == ("below", "left_early")

    expected_sources = {
        "resume",
        "portfolio_repos",
        "coding_test",
        "interview_scorecard",
        "employment_verification",
        "education_verification",
        "reference_checks",
    }
    assert set(RECRUITMENT_SOURCES.keys()) == expected_sources
    for meta in RECRUITMENT_SOURCES.values():
        assert meta["tier"] in ("low", "medium", "high")
        assert meta["alpha"] > 0 and meta["beta"] > 0

    assert DEFAULT_RUBRIC_V1 == {
        "Programming": 0.40,
        "Experience": 0.30,
        "Education": 0.15,
        "Communication": 0.15,
    }
    assert pytest.approx(sum(DEFAULT_RUBRIC_V1.values())) == 1.0


def test_weighted_match_math() -> None:
    scores = {
        "Programming": 90,
        "Experience": 80,
        "Education": 70,
        "Communication": 80,
    }
    # 90*0.4 + 80*0.3 + 70*0.15 + 80*0.15 = 36 + 24 + 10.5 + 12 = 82.5 -> 82 or 83
    expected = round(90 * 0.40 + 80 * 0.30 + 70 * 0.15 + 80 * 0.15)
    assert compute_overall_match(scores) == expected


def test_unverified_cap_60_on_resume_only_criteria() -> None:
    scores = {
        "Programming": 92.0,
        "Experience": 85.0,
        "Education": 88.0,
        "Communication": 78.0,
    }
    # Only resume and coding_test are present; Experience, Education, Communication
    # have no corroborating non-resume evidence so they must be capped at 60.
    evidence = [
        {
            "evidence_id": "EV-RES",
            "source_name": "resume",
            "evidence_type": "resume",
            "content": {"skills": ["C++"], "years_experience": 5},
        },
        {
            "evidence_id": "EV-CODE",
            "source_name": "coding_test",
            "evidence_type": "coding_test",
            "content": {"language": "C++", "score": 92, "passed": True},
        },
    ]
    capped = apply_unverified_cap(scores, evidence)
    assert capped["Programming"] == 92.0
    assert capped["Experience"] == 60.0
    assert capped["Education"] == 60.0
    assert capped["Communication"] == 60.0


def test_blind_screening_strips_protected_fields_and_redacts_prompt() -> None:
    pack = get_domain_pack("recruitment")
    case = {
        "case_id": "CAND-BLIND-1",
        "domain": "recruitment",
        "name": "Priya Sharma",
        "applicant_name": "Priya Sharma",
        "gender": "Female",
        "age": 27,
        "dob": "1999-04-12",
        "date_of_birth": "1999-04-12",
        "photo": "https://example.com/photo.jpg",
        "marital_status": "Single",
        "religion": "Hindu",
        "caste": "General",
        "address": "42 MG Road, Bengaluru",
        "institution": "IIT Bombay",
        "institution_name": "IIT Bombay",
        "university": "Mumbai University",
        "college": "St. Xavier College",
        "job_id": "JOB-CPP-01",
    }
    evidence = [
        {
            "evidence_id": "EV-1",
            "source_name": "resume",
            "evidence_type": "resume",
            "content": {
                "applicant_name": "Priya Sharma",
                "email": "priya.sharma@example.com",
                "institution": "IIT Bombay",
                "college": "St. Xavier College",
                "gender": "Female",
                "resume_text": (
                    "Priya Sharma (priya.sharma@example.com) graduated from IIT Bombay "
                    "and St. Xavier College with 5 years C++ experience."
                ),
            },
        }
    ]
    sanitized_case, sanitized_ev, excluded = pack.prepare_for_llm(case, evidence)

    for forbidden_key in (
        "name",
        "applicant_name",
        "gender",
        "age",
        "dob",
        "date_of_birth",
        "photo",
        "marital_status",
        "religion",
        "caste",
        "address",
        "institution",
        "institution_name",
        "university",
        "college",
    ):
        assert forbidden_key not in sanitized_case
        assert forbidden_key not in sanitized_ev[0]["content"]

    prompt = build_decision_prompt(sanitized_case, sanitized_ev)
    for sensitive_value in (
        "Priya Sharma",
        "priya.sharma@example.com",
        "IIT Bombay",
        "St. Xavier College",
        "Mumbai University",
        "Female",
        "1999-04-12",
        "42 MG Road",
        "Hindu",
    ):
        assert sensitive_value not in prompt
    assert "applicant_name" in excluded
    assert "institution" in excluded


def test_detect_conflicts_experience_degree_and_skill_vs_test() -> None:
    pack = get_domain_pack("recruitment")
    evidence = [
        {
            "evidence_id": "EV-RES",
            "source_name": "resume",
            "evidence_type": "resume",
            "content": {
                "years_experience": 6.0,
                "skills": ["C++", "Linux"],
                "core_language": "C++",
            },
        },
        {
            "evidence_id": "EV-EMP",
            "source_name": "employment_verification",
            "evidence_type": "employment_verification",
            "content": {"verified_years": 3.0},
        },
        {
            "evidence_id": "EV-EDU",
            "source_name": "education_verification",
            "evidence_type": "education_verification",
            "content": {"verified_in_registry": False, "degree": "B.Tech CS"},
        },
        {
            "evidence_id": "EV-CODE",
            "source_name": "coding_test",
            "evidence_type": "coding_test",
            "content": {"language": "C++", "score": 28, "passed": False},
        },
    ]
    conflicts = pack.detect_conflicts(evidence)
    types = {c["conflict_type"] for c in conflicts}
    assert "experience_mismatch" in types
    assert "degree_mismatch" in types
    assert "skill_test_contradiction" in types


def test_detect_missing_info_and_must_have_gate() -> None:
    pack = get_domain_pack("recruitment")
    evidence = [
        {
            "evidence_id": "EV-RES",
            "source_name": "resume",
            "evidence_type": "resume",
            "content": {"work_eligibility": False, "skills": ["Python"]},
        }
    ]
    missing = pack.detect_missing_info(
        evidence, ["resume", "coding_test", "employment_verification"]
    )
    missing_types = {m["evidence_type"] for m in missing}
    assert missing_types == {"coding_test", "employment_verification"}

    policy_res = pack.evaluate_policies(
        evidence,
        [],
        "RECOMMENDED",
        case={"must_haves": ["C++", "work_eligibility"]},
        excluded_fields=["applicant_name"],
        conflicts=[],
        scores={"Programming": 80, "Experience": 75, "Education": 70, "Communication": 75},
    )
    assert policy_res["hard_override"] == "NOT_RECOMMENDED"
    check_ids = {c["policy_id"] for c in policy_res["checks"]}
    assert {
        "POL-REC-BLIND",
        "POL-REC-UNVERIFIED",
        "POL-REC-MUST-HAVE",
        "POL-REC-CONFLICT",
    }.issubset(check_ids)


def test_error_attribution_categories() -> None:
    pack = get_domain_pack("recruitment")

    # override_correct: AI rejected, human overrode, candidate succeeded
    attr = pack.attribute_error(
        {
            "decision": "NOT_RECOMMENDED",
            "predicted_outcome": "below",
            "human_review": {"action": "overridden", "status": "overridden"},
        },
        "strong",
    )
    assert attr is not None and attr["category"] == "override_correct"

    # override_wrong: AI recommended, human overrode, candidate failed
    attr = pack.attribute_error(
        {
            "decision": "NOT_RECOMMENDED",
            "predicted_outcome": "below",
            "human_review": {"action": "overridden", "status": "overridden"},
        },
        "below",
    )
    assert attr is not None and attr["category"] == "override_wrong"

    # ignored_conflict
    attr = pack.attribute_error(
        {
            "decision": "RECOMMENDED",
            "predicted_outcome": "strong",
            "conflicts": [{"conflict_type": "experience_mismatch"}],
        },
        "below",
    )
    assert attr is not None and attr["category"] == "ignored_conflict"

    # missing_information
    attr = pack.attribute_error(
        {
            "decision": "NEEDS_REVIEW",
            "predicted_outcome": "meets",
            "conflicts": [],
            "missing_info": ["coding_test"],
        },
        "below",
    )
    assert attr is not None and attr["category"] == "missing_information"

    # unreliable_source
    attr = pack.attribute_error(
        {
            "decision": "NEEDS_REVIEW",
            "predicted_outcome": "meets",
            "conflicts": [],
            "missing_info": [],
            "evidence": [{"evidence_id": "EV-1", "source_name": "resume", "source_reliability": 0.45}],
        },
        "below",
    )
    assert attr is not None and attr["category"] == "unreliable_source"

    # overconfidence
    attr = pack.attribute_error(
        {
            "decision": "RECOMMENDED",
            "predicted_outcome": "strong",
            "conflicts": [],
            "missing_info": [],
            "evidence": [{"evidence_id": "EV-1", "source_name": "coding_test", "source_reliability": 0.9}],
            "uncertainty": {"llm_stated": 0.95, "final_confidence": 0.80},
        },
        "below",
    )
    assert attr is not None and attr["category"] == "overconfidence"

    # rubric_gap
    attr = pack.attribute_error(
        {
            "decision": "NEEDS_REVIEW",
            "predicted_outcome": "meets",
            "conflicts": [],
            "missing_info": [],
            "evidence": [{"evidence_id": "EV-1", "source_name": "coding_test", "source_reliability": 0.9}],
            "uncertainty": {"llm_stated": 0.65, "final_confidence": 0.62},
            "policy_checks": [{"policy_id": "POL-REC-MUST-HAVE", "passed": True}],
            "scores": {"Programming": 65, "Experience": 65, "Education": 70, "Communication": 70},
        },
        "below",
    )
    assert attr is not None and attr["category"] == "rubric_gap"

    # unforeseeable
    attr = pack.attribute_error(
        {
            "decision": "RECOMMENDED",
            "predicted_outcome": "strong",
            "conflicts": [],
            "missing_info": [],
            "evidence": [],
            "uncertainty": {"llm_stated": 0.60, "final_confidence": 0.60},
            "policy_checks": [{"policy_id": "POL-REC-MUST-HAVE", "passed": True}],
            "scores": {"Programming": 90, "Experience": 90, "Education": 90, "Communication": 90},
        },
        "left_early",
    )
    assert attr is not None and attr["category"] == "unforeseeable"


def test_not_recommended_pending_human_review_and_append_only_events(tmp_path: Any) -> None:
    repo = _setup_recruitment_repo(tmp_path)
    repo.create_custom_case(
        {
            "case_id": "CAND-REJ-1",
            "applicant_name": "Vikram Rao",
            "requested_amount": 0.0,
            "purpose": "Backend Software Engineer (C++)",
            "domain": "recruitment",
            "job_id": "JOB-CPP-01",
            "is_demo": 1,
        },
        [
            {
                "evidence_id": "EV-R1",
                "source_name": "resume",
                "evidence_type": "resume",
                "content": {"skills": ["C++"], "work_eligibility": False},
            },
            {
                "evidence_id": "EV-C1",
                "source_name": "coding_test",
                "evidence_type": "coding_test",
                "content": {"language": "C++", "score": 30, "passed": False},
            },
            {
                "evidence_id": "EV-E1",
                "source_name": "employment_verification",
                "evidence_type": "employment_verification",
                "content": {"verified_years": 2.0},
            },
            {
                "evidence_id": "EV-ED1",
                "source_name": "education_verification",
                "evidence_type": "education_verification",
                "content": {"verified_in_registry": True},
            },
        ],
    )
    pipeline = NirnayPipeline(repo=repo, settings=Settings(anthropic_api_key="", gemini_api_key=""))
    trace = pipeline.run_decision("CAND-REJ-1")

    assert trace["decision"] == "NOT_RECOMMENDED"
    assert trace["human_review"] == {
        "status": "pending_recruiter_confirmation",
        "reviewer": None,
        "action": None,
        "reason": None,
        "timestamp": None,
    }

    with pytest.raises(ValueError):
        pipeline.record_human_review(trace["trace_id"], "Recruiter A", "invalid_action", "reason")
    with pytest.raises(ValueError):
        pipeline.record_human_review(trace["trace_id"], "Recruiter A", "overridden", "   ")

    event = pipeline.record_human_review(
        trace["trace_id"],
        reviewer="Ananya (Hiring Lead)",
        action="overridden",
        reason="Strong open-source C++ portfolio compensates for test anxiety.",
    )
    assert event["action"] == "overridden"
    assert event["trace_id"] == trace["trace_id"]

    # Original AI trace in decisions_history must remain unchanged
    stored_trace = repo.get_decision_trace(trace["trace_id"])
    assert stored_trace is not None
    assert stored_trace["decision"] == "NOT_RECOMMENDED"
    assert stored_trace["human_review"]["status"] == "pending_recruiter_confirmation"

    reviews = repo.get_human_reviews(trace_id=trace["trace_id"])
    assert len(reviews) == 1
    assert reviews[0]["action"] == "overridden"


def test_candidate_summary_redaction_and_html() -> None:
    trace = {
        "trace_id": "TRC-CAND-1",
        "case_id": "CAND-1",
        "domain": "recruitment",
        "decision": "NEEDS_REVIEW",
        "overall_match": 72,
        "criteria_used": ["Programming", "Experience", "Education", "Communication"],
        "scores": {
            "Programming": 88.0,
            "Experience": 60.0,
            "Education": 80.0,
            "Communication": 60.0,
        },
        "capped_criteria": ["Experience", "Communication"],
        "missing_info": ["interview_scorecard"],
        "conflicts": [],
        "excluded_fields": ["applicant_name", "gender", "institution"],
        "evidence": [
            {
                "evidence_id": "EV-1",
                "source_name": "resume",
                "source_reliability": 0.50,
                "content": {"applicant_name": "Secret Name", "institution": "IIT Delhi"},
            }
        ],
        "uncertainty": {
            "final_confidence": 0.56,
            "missing_penalty": 0.30,
            "conflict_penalty": 0.0,
        },
        "human_review": {"status": "pending_recruiter_confirmation"},
    }
    summary = build_candidate_summary(trace, human_reviews=[])
    assert summary["decision"] == "Needs Review"
    assert summary["criteria_used"]
    assert summary["strengths"]
    assert summary["gaps"]
    assert summary["missing_or_unverified"]
    assert summary["what_could_change_outcome"]
    assert any(
        item.get("estimated_confidence_gain", 0) > 0
        for item in summary["what_could_change_outcome"]
    )
    assert summary["human_review_status"] == "pending_recruiter_confirmation"

    serialized = json.dumps(summary)
    assert "source_reliability" not in serialized
    assert "0.50" not in serialized
    assert "Secret Name" not in serialized
    assert "IIT Delhi" not in serialized
    assert "gender" not in serialized.lower()

    html_out = render_candidate_summary_html(summary)
    assert "<html" in html_out.lower()
    assert "Needs Review" in html_out
    assert "source_reliability" not in html_out


def test_llm_temperature_zero_and_fallback_and_cache(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    class _FakeMessages:
        def create(self, **kwargs: Any) -> Any:
            captured["claude"] = kwargs
            return SimpleNamespace(
                content=[
                    SimpleNamespace(
                        text=json.dumps(
                            {
                                "claims": [
                                    {
                                        "claim_id": "C1",
                                        "evidence_id": "EV-1",
                                        "statement": "Strong C++ score.",
                                        "stance": "supports",
                                        "polarity": "positive",
                                    }
                                ],
                                "proposed_decision": "RECOMMENDED",
                                "reasoning_path": [
                                    {
                                        "step": 1,
                                        "description": "Evaluated coding test.",
                                        "cited_evidence_ids": ["EV-1"],
                                    }
                                ],
                                "predicted_outcome": "strong",
                                "llm_stated_confidence": 0.88,
                                "criteria_scores": {
                                    "Programming": 90,
                                    "Experience": 85,
                                    "Education": 80,
                                    "Communication": 82,
                                },
                            }
                        )
                    )
                ]
            )

    class _FakeAnthropic:
        def __init__(self, **kwargs: Any) -> None:
            self.messages = _FakeMessages()

    monkeypatch.setattr(anthropic, "Anthropic", _FakeAnthropic)

    from google import genai

    class _FakeModels:
        def generate_content(self, **kwargs: Any) -> Any:
            captured["gemini"] = kwargs
            return SimpleNamespace(text="{}")

    class _FakeGenAI:
        def __init__(self, **kwargs: Any) -> None:
            self.models = _FakeModels()

    monkeypatch.setattr(genai, "Client", _FakeGenAI)

    claude = ClaudeProvider(Settings(anthropic_api_key="sk-test"))
    claude.generate_decision({"case_id": "C1", "domain": "recruitment"}, [])
    assert captured["claude"]["temperature"] == 0

    gemini = GeminiProvider(Settings(gemini_api_key="gem-test"))
    gemini.generate_decision({"case_id": "C1", "domain": "recruitment"}, [])
    gem_config = captured["gemini"].get("config")
    if isinstance(gem_config, dict):
        assert gem_config.get("temperature") == 0
    else:
        assert getattr(gem_config, "temperature", None) == 0

    # MockProvider rejects unseeded pasted resumes
    mock = MockProvider()
    with pytest.raises(RuntimeError, match="Offline mode"):
        mock.generate_decision({"case_id": "C-PASTE", "domain": "recruitment", "is_pasted": True}, [])

    # Claude -> Gemini -> Mock fallback with recruitment prompt
    class _FailProvider(LLMProvider):
        def __init__(self, name: str) -> None:
            self.name = name

        def generate_decision(self, case: dict[str, Any], evidence: list[dict[str, Any]], repair_prompt: str | None = None) -> str:
            raise RuntimeError("boom")

        def health_check(self) -> dict[str, Any]:
            return {"provider": self.name, "configured": True, "status": "ready", "model": self.name}

    router = LLMRouter(
        providers=[_FailProvider("anthropic"), _FailProvider("gemini"), MockProvider()],
        backoff_base=0.0,
    )
    resp = router.analyze_case(
        {"case_id": "CAND-SEEDED", "domain": "recruitment"},
        [
            {
                "evidence_id": "EV-1",
                "source_name": "coding_test",
                "evidence_type": "coding_test",
                "content": {"language": "C++", "score": 88, "passed": True},
            }
        ],
    )
    assert resp.provider_used == "mock"
    assert resp.criteria_scores is not None

    # Cache hit test in NirnayPipeline
    repo = _setup_recruitment_repo(tmp_path)
    repo.create_custom_case(
        {
            "case_id": "CAND-CACHE-1",
            "applicant_name": "Asha Nair",
            "requested_amount": 0.0,
            "purpose": "Backend Software Engineer (C++)",
            "domain": "recruitment",
            "job_id": "JOB-CPP-01",
            "is_demo": 1,
        },
        [
            {
                "evidence_id": "EV-RES",
                "source_name": "resume",
                "evidence_type": "resume",
                "content": {"skills": ["C++"], "years_experience": 4},
            },
            {
                "evidence_id": "EV-CODE",
                "source_name": "coding_test",
                "evidence_type": "coding_test",
                "content": {"language": "C++", "score": 88, "passed": True},
            },
            {
                "evidence_id": "EV-EMP",
                "source_name": "employment_verification",
                "evidence_type": "employment_verification",
                "content": {"verified_years": 4},
            },
            {
                "evidence_id": "EV-EDU",
                "source_name": "education_verification",
                "evidence_type": "education_verification",
                "content": {"verified_in_registry": True},
            },
        ],
    )

    call_count = 0

    class _CountingRouter(LLMRouter):
        def analyze_case(self, case: dict[str, Any], evidence: list[dict[str, Any]]) -> LLMResponse:
            nonlocal call_count
            call_count += 1
            return super().analyze_case(case, evidence)

    counting_router = _CountingRouter(providers=[MockProvider()], backoff_base=0.0)
    pipeline = NirnayPipeline(repo=repo, router=counting_router)

    trace1 = pipeline.run_decision("CAND-CACHE-1")
    trace2 = pipeline.run_decision("CAND-CACHE-1")
    assert call_count == 1
    assert trace1["decision"] == trace2["decision"]
    assert trace1["overall_match"] == trace2["overall_match"]
