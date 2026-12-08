"""Google Gemini LLM provider."""

from __future__ import annotations

from typing import Any

from google import genai
from google.genai import errors as genai_errors

from src.config import Settings, load_settings
from src.llm.base import (
    LLMProvider,
    ProviderAuthError,
    ProviderConfigurationError,
    build_decision_prompt,
)


class GeminiProvider(LLMProvider):
    """LLM provider backed by the official Google GenAI SDK."""

    name = "gemini"

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or load_settings()

    def health_check(self) -> dict[str, Any]:
        configured = bool(self.settings.gemini_api_key.strip())
        return {
            "provider": self.name,
            "configured": configured,
            "status": "ready" if configured else "unconfigured",
            "model": self.settings.gemini_model,
        }

    def generate_decision(
        self,
        case: dict[str, Any],
        evidence: list[dict[str, Any]],
        repair_prompt: str | None = None,
    ) -> str:
        api_key = self.settings.gemini_api_key.strip()
        if not api_key:
            raise ProviderConfigurationError("GEMINI_API_KEY is not configured")

        prompt = build_decision_prompt(case, evidence, repair_prompt=repair_prompt)
        timeout_ms = int(self.settings.llm_timeout_seconds * 1000)
        client = genai.Client(api_key=api_key, http_options={"timeout": timeout_ms})
        candidate_models = [self.settings.gemini_model]
        for fallback_model in ("gemini-3.5-flash-lite", "gemini-3.5-flash"):
            if fallback_model not in candidate_models:
                candidate_models.append(fallback_model)

        response = None
        last_exc: Exception | None = None
        for idx, model_name in enumerate(candidate_models):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config={"temperature": 0},
                )
                break
            except genai_errors.APIError as exc:
                code = getattr(exc, "code", None)
                if code in (401, 403):
                    raise ProviderAuthError(str(exc)) from exc
                last_exc = exc
                if code in (429, 503, 504) and idx < len(candidate_models) - 1:
                    continue
                raise
        if response is None and last_exc is not None:
            raise last_exc
        return (getattr(response, "text", None) or "").strip()
