"""Google Gemini LLM provider."""

from __future__ import annotations

from typing import Any

from google import genai

from src.config import Settings, load_settings
from src.llm.base import (
    LLMProvider,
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
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=self.settings.gemini_model,
            contents=prompt,
        )
        return (getattr(response, "text", None) or "").strip()
