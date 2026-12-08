"""Tests for LLM provider layer and fallback router."""

from __future__ import annotations

import json
from typing import Any

from src.config import Settings
from src.llm import (
    LLMProvider,
    LLMResponse,
    LLMRouter,
    MockProvider,
)


def _valid_payload(
    proposed_decision: str = "APPROVE",
    predicted_outcome: str = "repaid",
    confidence: float = 0.85,
) -> dict[str, Any]:
    return {
        "claims": [
            {
                "claim_id": "C1",
                "evidence_id": "EV-1",
                "statement": "Credit score is strong at 780.",
                "stance": "supports",
                "polarity": "positive",
            }
        ],
        "proposed_decision": proposed_decision,
        "reasoning_path": [
            {
                "step": 1,
                "description": "Reviewed CIBIL credit score.",
                "cited_evidence_ids": ["EV-1"],
            }
        ],
        "predicted_outcome": predicted_outcome,
        "llm_stated_confidence": confidence,
    }


class _StubProvider(LLMProvider):
    def __init__(
        self,
        name: str,
        responses: list[str | Exception],
        configured: bool = True,
    ) -> None:
        self.name = name
        self._responses = list(responses)
        self._configured = configured
        self.calls: list[str | None] = []

    def generate_decision(
        self,
        case: dict[str, Any],
        evidence: list[dict[str, Any]],
        repair_prompt: str | None = None,
    ) -> str:
        self.calls.append(repair_prompt)
        if not self._responses:
            raise RuntimeError("No more stub responses")
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def health_check(self) -> dict[str, Any]:
        return {
            "provider": self.name,
            "configured": self._configured,
            "status": "ready" if self._configured else "unconfigured",
            "model": f"{self.name}-stub",
        }


SAMPLE_CASE = {
    "case_id": "CASE-TEST",
    "applicant_name": "Rohan Kulkarni",
    "requested_amount": 1200000,
    "currency": "INR",
    "purpose": "Home Renovation",
}

SAMPLE_EVIDENCE = [
    {
        "evidence_id": "EV-1",
        "source_name": "credit_bureau",
        "evidence_type": "credit_score",
        "content": {"score": 780, "dti": 0.22},
    }
]


def test_claude_failure_falls_back_to_gemini() -> None:
    claude = _StubProvider(
        "anthropic",
        [
            RuntimeError("rate limit"),
            RuntimeError("rate limit"),
            RuntimeError("rate limit"),
        ],
    )
    gemini = _StubProvider("gemini", [json.dumps(_valid_payload())])
    router = LLMRouter(providers=[claude, gemini], backoff_base=0.0)

    result = router.analyze_case(SAMPLE_CASE, SAMPLE_EVIDENCE)

    assert isinstance(result, LLMResponse)
    assert result.provider_used == "gemini"
    assert result.proposed_decision == "APPROVE"
    assert len(claude.calls) == 3  # 1 initial + 2 transient retries
    assert len(gemini.calls) == 1


def test_invalid_json_retries_once_then_falls_back() -> None:
    claude = _StubProvider("anthropic", ["not json", "still not json"])
    gemini = _StubProvider("gemini", [json.dumps(_valid_payload())])
    router = LLMRouter(providers=[claude, gemini], backoff_base=0.0)

    result = router.analyze_case(SAMPLE_CASE, SAMPLE_EVIDENCE)

    assert result.provider_used == "gemini"
    assert len(claude.calls) == 2
    assert claude.calls[0] is None
    assert claude.calls[1] is not None  # repair prompt provided
    assert len(gemini.calls) == 1


def test_markdown_fenced_json_is_parsed() -> None:
    fenced = f"```json\n{json.dumps(_valid_payload())}\n```"
    provider = _StubProvider("anthropic", [fenced])
    router = LLMRouter(providers=[provider], backoff_base=0.0)

    result = router.analyze_case(SAMPLE_CASE, SAMPLE_EVIDENCE)

    assert result.provider_used == "anthropic"
    assert result.proposed_decision == "APPROVE"
    assert result.llm_stated_confidence == 0.85
    assert result.claims[0]["claim_id"] == "C1"


def test_missing_keys_fall_through_to_mock() -> None:
    settings = Settings(anthropic_api_key="", gemini_api_key="")
    router = LLMRouter(settings=settings, backoff_base=0.0)

    health = router.get_health()
    assert [h["provider"] for h in health] == ["anthropic", "gemini", "mock"]
    assert health[0]["configured"] is False
    assert health[1]["configured"] is False
    assert health[2]["configured"] is True

    result = router.analyze_case(SAMPLE_CASE, SAMPLE_EVIDENCE)
    assert result.provider_used == "mock"
    assert result.proposed_decision in {"APPROVE", "REJECT", "ESCALATE_TO_HUMAN"}


def test_mock_provider_handles_cases_a_through_e() -> None:
    from scripts.seed_db import _build_demo_cases

    provider = MockProvider()
    router = LLMRouter(providers=[provider], backoff_base=0.0)

    demo_cases = _build_demo_cases()
    assert len(demo_cases) == 5

    decisions: dict[str, LLMResponse] = {}
    for case, evidence in demo_cases:
        res = router.analyze_case(case, evidence)
        assert res.provider_used == "mock"
        assert res.claims
        assert res.reasoning_path
        assert res.predicted_outcome in {"repaid", "defaulted"}
        assert 0.0 <= res.llm_stated_confidence <= 1.0
        decisions[case["case_id"]] = res

    assert decisions["CASE-A"].proposed_decision == "APPROVE"
    assert decisions["CASE-B"].proposed_decision == "ESCALATE_TO_HUMAN"
    assert decisions["CASE-C"].proposed_decision == "ESCALATE_TO_HUMAN"
    assert decisions["CASE-D"].proposed_decision == "REJECT"
    assert decisions["CASE-E"].proposed_decision == "APPROVE"
