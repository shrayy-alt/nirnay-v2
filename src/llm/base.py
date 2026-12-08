"""Base abstractions and shared prompt builder for LLM providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
import json
from typing import Any


class ProviderConfigurationError(RuntimeError):
    """Raised when a provider is missing required configuration or credentials."""


class ProviderAuthError(RuntimeError):
    """Raised when a provider fails authentication or permission checks (401/403)."""


@dataclass(frozen=True)
class LLMResponse:
    """Validated structured response from an LLM provider."""

    claims: list[dict[str, Any]]
    proposed_decision: str
    reasoning_path: list[dict[str, Any]]
    predicted_outcome: str
    llm_stated_confidence: float
    provider_used: str
    raw_text: str


class LLMProvider(ABC):
    """Abstract base class for Nirnay LLM providers."""

    name: str

    @abstractmethod
    def generate_decision(
        self,
        case: dict[str, Any],
        evidence: list[dict[str, Any]],
        repair_prompt: str | None = None,
    ) -> str:
        """Return raw JSON text proposing a loan underwriting decision."""

    @abstractmethod
    def health_check(self) -> dict[str, Any]:
        """Return provider readiness metadata."""


def build_decision_prompt(
    case: dict[str, Any],
    evidence: list[dict[str, Any]],
    repair_prompt: str | None = None,
) -> str:
    """Build the structured underwriting prompt for LLM providers."""
    base = (
        "You are an auditable credit underwriting assistant for Nirnay.\n"
        "Analyze the applicant case and evidence records below, and respond with ONLY valid JSON "
        "(no markdown, no commentary) matching this exact schema:\n"
        "{\n"
        '  "claims": [\n'
        '    {"claim_id": "C1", "evidence_id": "<EV-ID>", "statement": "...", '
        '"stance": "supports|contradicts|neutral", "polarity": "positive|negative"}\n'
        "  ],\n"
        '  "proposed_decision": "APPROVE|REJECT|ESCALATE_TO_HUMAN",\n'
        '  "reasoning_path": [\n'
        '    {"step": 1, "description": "...", "cited_evidence_ids": ["<EV-ID>"]}\n'
        "  ],\n"
        '  "predicted_outcome": "repaid|defaulted",\n'
        '  "llm_stated_confidence": 0.85\n'
        "}\n\n"
        f"Case:\n{json.dumps(case, indent=2)}\n\n"
        f"Evidence:\n{json.dumps(evidence, indent=2)}\n"
    )
    if repair_prompt:
        return f"{base}\nREPAIR INSTRUCTION:\n{repair_prompt}\n"
    return base
