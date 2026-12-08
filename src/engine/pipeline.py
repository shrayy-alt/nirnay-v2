"""End-to-end underwriting and learning pipeline orchestrator."""

from __future__ import annotations

from typing import Any

from src.config import Settings, load_settings
from src.db.repository import NirnayRepository
from src.engine.attribution import attribute_error
from src.engine.confidence import compute_confidence, decide_final_action
from src.engine.conflict_detector import detect_conflicts
from src.engine.graph import build_evidence_graph
from src.engine.learning import (
    compute_brier_score,
    recompute_calibration_bins,
    update_source_reliabilities,
)
from src.engine.missing_info import detect_missing_info
from src.engine.policy_engine import evaluate_policies
from src.engine.provenance import enrich_provenance
from src.engine.trace import build_and_validate_trace
from src.llm.router import LLMRouter

VALID_OUTCOMES = ("repaid", "defaulted")


class NirnayPipeline:
    """Coordinates evidence provenance, reasoning, policy checks, and outcome learning."""

    def __init__(
        self,
        repo: NirnayRepository,
        router: LLMRouter | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.repo = repo
        self.settings = settings or load_settings()
        self.router = router or LLMRouter(settings=self.settings)

    def run_decision(self, case_id: str) -> dict[str, Any]:
        """Execute the full underwriting pipeline for a case and persist its trace."""
        # 1. Load applicant case.
        case = self.repo.get_case(case_id)
        if case is None:
            raise KeyError(f"Unknown case_id: {case_id}")

        # 2. Load evidence, reference priors, policies, required types, and calibration bins.
        raw_evidence = self.repo.get_evidence_for_case(case_id)
        sources = self.repo.get_sources()
        policies = self.repo.get_policies()
        required_types = self.repo.get_required_evidence("loan_application")
        calibration_bins = self.repo.get_calibration_bins()

        # 3. Enrich evidence with SHA-256 content hashes and Beta source reliabilities.
        enriched_evidence = enrich_provenance(raw_evidence, sources)

        # 4. Run LLM reasoning across configured providers with fallback/repair.
        llm_resp = self.router.analyze_case(case, enriched_evidence)

        # 5. Detect quantitative and categorical contradictions across evidence.
        conflicts = detect_conflicts(enriched_evidence)

        # 6. Check for missing required evidence types.
        missing_info = detect_missing_info(enriched_evidence, required_types)

        # 7. Evaluate deterministic hard and soft policy rules.
        policy_result = evaluate_policies(
            enriched_evidence, policies, llm_resp.proposed_decision
        )

        # 8. Compute calibrated confidence breakdown.
        uncertainty = compute_confidence(
            evidence=enriched_evidence,
            claims=llm_resp.claims,
            conflicts=conflicts,
            missing_info=missing_info,
            soft_policy_penalty=float(policy_result["soft_penalty"]),
            llm_stated=llm_resp.llm_stated_confidence,
            calibration_bins=calibration_bins,
        )

        # 9. Apply hard overrides and escalation rules for final decision.
        final_decision = decide_final_action(
            proposed_decision=llm_resp.proposed_decision,
            hard_override=policy_result["hard_override"],
            final_confidence=uncertainty["final_confidence"],
            conflicts=conflicts,
            missing_info=missing_info,
            threshold=self.settings.confidence_threshold,
        )

        # 10. Build directed NetworkX evidence graph.
        evidence_graph = build_evidence_graph(
            evidence=enriched_evidence,
            claims=llm_resp.claims,
            conflicts=conflicts,
            policy_checks=policy_result["checks"],
            final_decision=final_decision,
        )

        # 11. Assemble and validate the formal decision trace against JSON Schema.
        trace = build_and_validate_trace(
            case_id=case_id,
            provider_used=llm_resp.provider_used,
            evidence=enriched_evidence,
            evidence_graph=evidence_graph,
            reasoning_path=llm_resp.reasoning_path,
            conflicts=conflicts,
            missing_info=missing_info,
            policy_checks=policy_result["checks"],
            uncertainty=uncertainty,
            decision=final_decision,
            predicted_outcome=llm_resp.predicted_outcome,
        )

        # 12. Persist validated trace to SQLite.
        self.repo.save_decision_trace(trace)

        # 13. Return the persisted trace.
        return trace

    def record_outcome(self, trace_id: str, actual_outcome: str) -> dict[str, Any]:
        """Resolve a pending decision trace, attribute errors, and update calibration/priors."""
        trace = self.repo.get_decision_trace(trace_id)
        if trace is None:
            raise KeyError(f"Unknown trace_id: {trace_id}")

        if trace.get("actual_outcome") is not None:
            raise ValueError(f"Outcome already recorded for trace_id: {trace_id}")

        if actual_outcome not in VALID_OUTCOMES:
            raise ValueError(
                f"Invalid actual_outcome '{actual_outcome}'; expected one of {VALID_OUTCOMES}."
            )

        before_resolved = self.repo.list_resolved_decisions()
        before_brier = compute_brier_score(before_resolved)

        attribution = attribute_error(trace, actual_outcome)
        self.repo.update_decision_outcome(trace_id, actual_outcome, attribution)

        sources = self.repo.get_sources()
        source_updates = update_source_reliabilities(trace, actual_outcome, sources)
        for upd in source_updates:
            self.repo.update_source_beta(
                upd["source_name"],
                float(upd["alpha"]),
                float(upd["beta"]),
                str(upd["reason"]),
            )

        after_resolved = self.repo.list_resolved_decisions()
        after_brier = compute_brier_score(after_resolved)
        new_bins = recompute_calibration_bins(after_resolved)
        self.repo.save_calibration_bins(new_bins)

        updated_trace = self.repo.get_decision_trace(trace_id)
        return {
            "trace": updated_trace,
            "before_brier": before_brier,
            "after_brier": after_brier,
            "source_updates": source_updates,
        }

    def simulate_pending_outcomes(self) -> list[dict[str, Any]]:
        """Resolve all pending decisions using each case's seeded_outcome (default 'repaid')."""
        pending_traces = self.repo.list_pending_decisions()
        results: list[dict[str, Any]] = []
        for trace in pending_traces:
            case = self.repo.get_case(str(trace["case_id"]))
            outcome = (case.get("seeded_outcome") if case else None) or "repaid"
            results.append(self.record_outcome(str(trace["trace_id"]), str(outcome)))
        return results
