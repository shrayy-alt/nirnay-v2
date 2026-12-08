"""DomainPack abstraction for pluggable decision domains on Nirnay."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class DomainPack(ABC):
    """Abstract base class defining a decision domain pack for Nirnay."""

    domain_id: str
    display_name: str
    decision_type: str
    positive_outcomes: tuple[str, ...]
    negative_outcomes: tuple[str, ...]
    valid_outcomes: tuple[str, ...]
    decision_labels: dict[str, str]

    @abstractmethod
    def prepare_for_llm(
        self,
        case: dict[str, Any],
        evidence: list[dict[str, Any]],
    ) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
        """Prepare case and evidence for LLM consumption, returning excluded fields."""

    @abstractmethod
    def detect_conflicts(
        self, evidence: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Detect deterministic contradictions across evidence records."""

    @abstractmethod
    def detect_missing_info(
        self,
        evidence: list[dict[str, Any]],
        required_types: list[str],
    ) -> list[dict[str, Any]]:
        """Return missing required evidence items with policy attribution and penalty."""

    @abstractmethod
    def evaluate_policies(
        self,
        evidence: list[dict[str, Any]],
        policies: list[dict[str, Any]],
        proposed_decision: str,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Evaluate deterministic hard and soft policy rules."""

    @abstractmethod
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
        """Apply deterministic policy overrides and escalation rules."""

    @abstractmethod
    def attribute_error(
        self,
        trace: dict[str, Any],
        actual_outcome: str,
    ) -> dict[str, Any] | None:
        """Assign a primary error category when a resolved prediction was wrong."""

    @abstractmethod
    def build_trace_extras(
        self,
        *,
        case: dict[str, Any],
        evidence: list[dict[str, Any]],
        llm_resp: Any,
        policy_result: dict[str, Any],
        excluded_fields: list[str],
    ) -> dict[str, Any]:
        """Build domain-specific extra fields to merge into the decision trace."""
