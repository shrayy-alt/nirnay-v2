"""Anthropic Claude LLM provider."""

from __future__ import annotations

import inspect
from typing import Any

import anthropic

from src.config import Settings, load_settings
from src.llm.base import (
    LLMProvider,
    ProviderAuthError,
    ProviderConfigurationError,
    build_decision_prompt,
)


class ClaudeProvider(LLMProvider):
    """LLM provider backed by the official Anthropic Python SDK."""

    name = "anthropic"

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or load_settings()

    def health_check(self) -> dict[str, Any]:
        configured = bool(self.settings.anthropic_api_key.strip())
        return {
            "provider": self.name,
            "configured": configured,
            "status": "ready" if configured else "unconfigured",
            "model": self.settings.claude_model,
        }

    def generate_decision(
        self,
        case: dict[str, Any],
        evidence: list[dict[str, Any]],
        repair_prompt: str | None = None,
    ) -> str:
        api_key = self.settings.anthropic_api_key.strip()
        if not api_key:
            raise ProviderConfigurationError("ANTHROPIC_API_KEY is not configured")

        prompt = build_decision_prompt(case, evidence, repair_prompt=repair_prompt)
        client = anthropic.Anthropic(
            api_key=api_key,
            timeout=self.settings.llm_timeout_seconds,
        )
        create_kwargs: dict[str, Any] = {
            "model": self.settings.claude_model,
            "max_tokens": 1500,
            "messages": [{"role": "user", "content": prompt}],
        }
        try:
            sig = inspect.signature(client.messages.create)
            if "temperature" in sig.parameters or any(
                p.kind == inspect.Parameter.VAR_KEYWORD
                for p in sig.parameters.values()
            ):
                create_kwargs["temperature"] = 0
        except (TypeError, ValueError):
            pass

        try:
            message = client.messages.create(**create_kwargs)
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            raise ProviderAuthError(str(exc)) from exc
        parts: list[str] = []
        for block in getattr(message, "content", []) or []:
            text = getattr(block, "text", None)
            if isinstance(text, str):
                parts.append(text)
        return "\n".join(parts).strip()
