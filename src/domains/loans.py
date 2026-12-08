"""Loan underwriting DomainPack delegating to Nirnay's core loan engine."""

from __future__ import annotations

from typing import Any

from src.domains.base import DomainPack
from src.engine.attribution import attribute_error as loan_attribute_error
from src.engine.confidence import decide_final_action as loan_decide_final_action
from src.engine.conflict_detector import detect_conflicts as loan_detect_conflicts
from src.engine.missing_info import detect_missing_info as loan_detect_missing_info
from src.engine.policy_engine import evaluate_policies as loan_evaluate_policies


class LoansPack(DomainPack):
    """DomainPack for loan underwriting with 100% parity to the original engine."""

    domain_id: str = "loans"
    display_name: str = "Loan Underwriting"
    decision_type: str = "loan_application"
    positive_outcomes: tuple[str, ...] = ("repaid",)
    negative_outcomes: tuple[str, ...] = ("defaulted",)
    valid_outcomes: tuple[str, ...] = ("repaid", "defaulted")
    decision_labels: dict[str, str] = {
        "APPROVE": "Approve",
        "REJECT": "Reject",
        "ESCALATE_TO_HUMAN": "Escalate to Human",
    }

    def prepare_for_llm(
        self,
        case: dict[str, Any],
        evidence: list[dict[str, Any]],
    ) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
        return case, evidence, []

    def detect_conflicts(
        self, evidence: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        return loan_detect_conflicts(evidence)

    def detect_missing_info(
        self,
        evidence: list[dict[str, Any]],
        required_types: list[str],
    ) -> list[dict[str, Any]]:
        return loan_detect_missing_info(evidence, required_types)

    def evaluate_policies(
        self,
        evidence: list[dict[str, Any]],
        policies: list[dict[str, Any]],
        proposed_decision: str,
        **kwargs: Any,
    ) -> dict[str, Any]:
        return loan_evaluate_policies(evidence, policies, proposed_decision)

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
        return loan_decide_final_action(
            proposed_decision=proposed_decision,
            hard_override=hard_override,
            final_confidence=final_confidence,
            conflicts=conflicts,
            missing_info=missing_info,
            threshold=threshold,
        )

    def attribute_error(
        self,
        trace: dict[str, Any],
        actual_outcome: str,
    ) -> dict[str, Any] | None:
        return loan_attribute_error(trace, actual_outcome)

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
