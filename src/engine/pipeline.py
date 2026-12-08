"""End-to-end underwriting and learning pipeline orchestrator."""

from __future__ import annotations

from typing import Any

from src.config import Settings, load_settings
from src.db.repository import NirnayRepository
from src.domains import get_domain_pack
from src.engine.confidence import compute_confidence
from src.engine.graph import build_evidence_graph
from src.engine.learning import (
    compute_brier_score,
    recompute_calibration_bins,
    update_source_reliabilities,
)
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
        # 1. Load case and resolve its DomainPack.
        case = self.repo.get_case(case_id)
        if case is None:
            raise KeyError(f"Unknown case_id: {case_id}")

        domain = str(case.get("domain") or "loans")
        pack = get_domain_pack(domain)

        # 2. Load evidence, reference priors, policies, required types, and calibration bins.
        raw_evidence = self.repo.get_evidence_for_case(case_id)
        sources = self.repo.get_sources(domain=domain)
        policies = self.repo.get_policies(domain=domain)
        required_types = self.repo.get_required_evidence(pack.decision_type)
        calibration_bins = self.repo.get_calibration_bins(domain=domain)

        # 3. Enrich evidence with SHA-256 content hashes and Beta source reliabilities.
        enriched_evidence = enrich_provenance(raw_evidence, sources)

        # 4. Prepare sanitized inputs and run LLM reasoning across configured providers.
        sanitized_case, sanitized_evidence, excluded_fields = pack.prepare_for_llm(
            case, enriched_evidence
        )
        llm_resp = self.router.analyze_case(sanitized_case, sanitized_evidence)

        # 5. Detect quantitative and categorical contradictions across evidence.
        conflicts = pack.detect_conflicts(enriched_evidence)

        # 6. Check for missing required evidence types.
        missing_info = pack.detect_missing_info(enriched_evidence, required_types)

        # 7. Evaluate deterministic hard and soft policy rules.
        policy_result = pack.evaluate_policies(
            enriched_evidence,
            policies,
            llm_resp.proposed_decision,
            case=case,
            llm_resp=llm_resp,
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
        final_decision = pack.decide_final_action(
            proposed_decision=llm_resp.proposed_decision,
            hard_override=policy_result["hard_override"],
            final_confidence=uncertainty["final_confidence"],
            conflicts=conflicts,
            missing_info=missing_info,
            threshold=self.settings.confidence_threshold,
            case=case,
            llm_resp=llm_resp,
            policy_result=policy_result,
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
        extras = pack.build_trace_extras(
            case=case,
            evidence=enriched_evidence,
            llm_resp=llm_resp,
            policy_result=policy_result,
            excluded_fields=excluded_fields,
        )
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
            extras=extras,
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

        domain = str(trace.get("domain") or "loans")
        pack = get_domain_pack(domain)

        if actual_outcome not in pack.valid_outcomes:
            raise ValueError(
                f"Invalid actual_outcome '{actual_outcome}'; expected one of {pack.valid_outcomes}."
            )

        before_resolved = self.repo.list_resolved_decisions(domain=domain)
        before_brier = compute_brier_score(before_resolved)

        attribution = pack.attribute_error(trace, actual_outcome)
        self.repo.update_decision_outcome(trace_id, actual_outcome, attribution)

        sources = self.repo.get_sources(domain=domain)
        source_updates = update_source_reliabilities(trace, actual_outcome, sources)
        for upd in source_updates:
            self.repo.update_source_beta(
                upd["source_name"],
                float(upd["alpha"]),
                float(upd["beta"]),
                str(upd["reason"]),
            )

        after_resolved = self.repo.list_resolved_decisions(domain=domain)
        after_brier = compute_brier_score(after_resolved)
        new_bins = recompute_calibration_bins(after_resolved)
        self.repo.save_calibration_bins(new_bins, domain=domain)

        updated_trace = self.repo.get_decision_trace(trace_id)
        return {
            "trace": updated_trace,
            "before_brier": before_brier,
            "after_brier": after_brier,
            "source_updates": source_updates,
        }

    def simulate_pending_outcomes(
        self, domain: str | None = "loans"
    ) -> list[dict[str, Any]]:
        """Resolve all pending decisions using each case's seeded_outcome."""
        pending_traces = self.repo.list_pending_decisions(domain=domain)
        results: list[dict[str, Any]] = []
        for trace in pending_traces:
            case = self.repo.get_case(str(trace["case_id"]))
            trace_domain = str(trace.get("domain") or "loans")
            pack = get_domain_pack(trace_domain)
            default_outcome = pack.positive_outcomes[0]
            outcome = (case.get("seeded_outcome") if case else None) or default_outcome
            results.append(self.record_outcome(str(trace["trace_id"]), str(outcome)))
        return results
