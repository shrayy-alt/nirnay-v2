"""LLM fallback router with transient retries, fence stripping, and JSON repair."""

from __future__ import annotations

import json
import re
import time
from typing import Any

from src.config import Settings, load_settings
from src.llm.base import (
    LLMProvider,
    LLMResponse,
    ProviderAuthError,
    ProviderConfigurationError,
)
from src.llm.claude_provider import ClaudeProvider
from src.llm.gemini_provider import GeminiProvider
from src.llm.mock_provider import MockProvider

VALID_DECISIONS = {
    "APPROVE",
    "REJECT",
    "ESCALATE_TO_HUMAN",
    "RECOMMENDED",
    "NEEDS_REVIEW",
    "NOT_RECOMMENDED",
}
VALID_OUTCOMES = {
    "repaid",
    "defaulted",
    "strong",
    "meets",
    "below",
    "left_early",
}
VALID_STANCES = {"supports", "contradicts", "neutral"}
VALID_POLARITIES = {"positive", "negative"}

_FENCE_RE = re.compile(r"^```(?:json)?\s*\n?(.*?)\n?```$", re.DOTALL | re.IGNORECASE)


class LLMRouter:
    """Routes underwriting prompts across ordered providers with resilience."""

    def __init__(
        self,
        providers: list[LLMProvider] | None = None,
        settings: Settings | None = None,
        backoff_base: float = 0.5,
    ) -> None:
        self.settings = settings or load_settings()
        self.backoff_base = backoff_base
        self.providers = providers if providers is not None else [
            ClaudeProvider(self.settings),
            GeminiProvider(self.settings),
            MockProvider(self.settings),
        ]

    def get_health(self) -> list[dict[str, Any]]:
        """Return health_check dicts for all configured providers in order."""
        return [provider.health_check() for provider in self.providers]

    def analyze_case(
        self,
        case: dict[str, Any],
        evidence: list[dict[str, Any]],
    ) -> LLMResponse:
        """Try providers in order until a valid structured response is produced."""
        errors: list[str] = []

        for provider in self.providers:
            health = provider.health_check()
            if health.get("configured") is False:
                errors.append(f"{provider.name}: unconfigured")
                continue

            try:
                raw_text = self._call_with_retries(provider, case, evidence)
            except (ProviderConfigurationError, ProviderAuthError) as exc:
                errors.append(f"{provider.name}: {exc}")
                continue
            except Exception as exc:
                errors.append(f"{provider.name}: {exc}")
                continue

            parsed, validation_error = _parse_and_validate(raw_text)
            if parsed is not None:
                return _to_response(parsed, provider.name, raw_text)

            # Retry once with a repair prompt on invalid JSON / schema.
            repair_msg = (
                f"Previous output was invalid ({validation_error}). "
                "Return ONLY valid JSON matching the required schema."
            )
            try:
                repaired_text = provider.generate_decision(
                    case, evidence, repair_prompt=repair_msg
                )
            except Exception as exc:
                errors.append(f"{provider.name} repair failed: {exc}")
                continue

            parsed_repaired, repair_err = _parse_and_validate(repaired_text)
            if parsed_repaired is not None:
                return _to_response(parsed_repaired, provider.name, repaired_text)

            errors.append(f"{provider.name}: invalid JSON after repair ({repair_err})")

        raise RuntimeError(f"All LLM providers failed: {'; '.join(errors)}")

    def _call_with_retries(
        self,
        provider: LLMProvider,
        case: dict[str, Any],
        evidence: list[dict[str, Any]],
        max_retries: int = 2,
    ) -> str:
        last_exc: Exception | None = None
        for attempt in range(max_retries + 1):
            try:
                return provider.generate_decision(case, evidence)
            except (ProviderConfigurationError, ProviderAuthError):
                raise
            except Exception as exc:
                last_exc = exc
                if attempt < max_retries and self.backoff_base > 0:
                    time.sleep(self.backoff_base * (2**attempt))
        assert last_exc is not None
        raise last_exc


def _strip_code_fences(raw_text: str) -> str:
    stripped = raw_text.strip()
    match = _FENCE_RE.match(stripped)
    if match:
        return match.group(1).strip()
    return stripped


def _parse_and_validate(raw_text: str) -> tuple[dict[str, Any] | None, str | None]:
    cleaned = _strip_code_fences(raw_text)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        return None, f"JSON decode error: {exc.msg}"

    if not isinstance(data, dict):
        return None, "Root JSON value must be an object"

    required_keys = {
        "claims",
        "proposed_decision",
        "reasoning_path",
        "predicted_outcome",
        "llm_stated_confidence",
    }
    missing = required_keys - set(data.keys())
    if missing:
        return None, f"Missing required keys: {sorted(missing)}"

    if data["proposed_decision"] not in VALID_DECISIONS:
        return None, f"Invalid proposed_decision: {data['proposed_decision']}"

    if data["predicted_outcome"] not in VALID_OUTCOMES:
        return None, f"Invalid predicted_outcome: {data['predicted_outcome']}"

    conf = data["llm_stated_confidence"]
    if not isinstance(conf, (int, float)) or isinstance(conf, bool) or not (0.0 <= float(conf) <= 1.0):
        return None, f"Invalid llm_stated_confidence: {conf}"

    claims = data["claims"]
    if not isinstance(claims, list):
        return None, "claims must be a list"
    for claim in claims:
        if not isinstance(claim, dict):
            return None, "Each claim must be an object"
        for field in ("claim_id", "evidence_id", "statement", "stance", "polarity"):
            if field not in claim:
                return None, f"Claim missing field: {field}"
        if claim["stance"] not in VALID_STANCES:
            return None, f"Invalid claim stance: {claim['stance']}"
        if claim["polarity"] not in VALID_POLARITIES:
            return None, f"Invalid claim polarity: {claim['polarity']}"

    reasoning = data["reasoning_path"]
    if not isinstance(reasoning, list):
        return None, "reasoning_path must be a list"
    for step in reasoning:
        if not isinstance(step, dict):
            return None, "Each reasoning_path item must be an object"
        for field in ("step", "description", "cited_evidence_ids"):
            if field not in step:
                return None, f"Reasoning step missing field: {field}"
        if not isinstance(step["cited_evidence_ids"], list):
            return None, "cited_evidence_ids must be a list"

    if "criteria_scores" in data and data["criteria_scores"] is not None:
        if not isinstance(data["criteria_scores"], dict):
            return None, "criteria_scores must be an object"
        for k, v in data["criteria_scores"].items():
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                return None, f"Invalid score for criterion {k}: {v}"

    return data, None


def _to_response(data: dict[str, Any], provider_name: str, raw_text: str) -> LLMResponse:
    raw_scores = data.get("criteria_scores")
    criteria_scores = (
        {str(k): float(v) for k, v in raw_scores.items()}
        if isinstance(raw_scores, dict)
        else None
    )
    return LLMResponse(
        claims=data["claims"],
        proposed_decision=data["proposed_decision"],
        reasoning_path=data["reasoning_path"],
        predicted_outcome=data["predicted_outcome"],
        llm_stated_confidence=float(data["llm_stated_confidence"]),
        provider_used=provider_name,
        raw_text=raw_text,
        criteria_scores=criteria_scores,
    )
