"""End-to-end underwriting and learning pipeline orchestrator."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from src.config import Settings, load_settings
from src.db.repository import NirnayRepository, _utc_now_iso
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
from src.llm.base import LLMResponse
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

        if domain == "recruitment" and case.get("job_id"):
            job = self.repo.get_job(str(case["job_id"]))
            if job:
                case = dict(case)
                case.setdefault("must_haves", job.get("must_haves") or [])
                case.setdefault("rubric", job.get("rubric") or {})

        # 2. Load evidence, reference priors, policies, required types, and calibration bins.
        raw_evidence = self.repo.get_evidence_for_case(case_id)
        sources = self.repo.get_sources(domain=domain)
        policies = self.repo.get_policies(domain=domain)
        required_types = self.repo.get_required_evidence(pack.decision_type)
        calibration_bins = self.repo.get_calibration_bins(domain=domain)

        # 3. Enrich evidence with SHA-256 content hashes and Beta source reliabilities.
        enriched_evidence = enrich_provenance(raw_evidence, sources)

        # 4. Prepare sanitized inputs and run LLM reasoning (with SQLite cache for recruitment).
        sanitized_case, sanitized_evidence, excluded_fields = pack.prepare_for_llm(
            case, enriched_evidence
        )
        llm_resp = self._analyze_with_cache(
            domain=domain,
            pack=pack,
            sanitized_case=sanitized_case,
            sanitized_evidence=sanitized_evidence,
        )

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
            excluded_fields=excluded_fields,
            conflicts=conflicts,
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
        policy_result = dict(policy_result)
        policy_result["final_decision"] = final_decision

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

    def record_human_review(
        self,
        trace_id: str,
        reviewer: str,
        action: str,
        reason: str,
    ) -> dict[str, Any]:
        """Append an immutable human review event without mutating the original AI trace."""
        trace = self.repo.get_decision_trace(trace_id)
        if trace is None:
            raise KeyError(f"Unknown trace_id: {trace_id}")
        if action not in ("confirmed", "overridden"):
            raise ValueError(
                f"Invalid human review action '{action}'; expected 'confirmed' or 'overridden'."
            )
        if not reviewer or not str(reviewer).strip():
            raise ValueError("Reviewer name must be non-empty.")
        if not reason or not str(reason).strip():
            raise ValueError("Human review reason must be non-empty.")

        timestamp = _utc_now_iso()
        review_payload = {
            "trace_id": trace_id,
            "case_id": str(trace["case_id"]),
            "status": action,
            "reviewer": str(reviewer).strip(),
            "action": action,
            "reason": str(reason).strip(),
            "timestamp": timestamp,
        }
        review_id = self.repo.add_human_review(review_payload)
        return {"review_id": review_id, **review_payload}

    def _active_model_name(self) -> str:
        for h in self.router.get_health():
            if h.get("configured", True):
                return str(h.get("model") or h.get("provider") or "unknown")
        return "mock"

    def _analyze_with_cache(
        self,
        *,
        domain: str,
        pack: Any,
        sanitized_case: dict[str, Any],
        sanitized_evidence: list[dict[str, Any]],
    ) -> LLMResponse:
        if domain != "recruitment":
            return self.router.analyze_case(sanitized_case, sanitized_evidence)

        evidence_hash = hashlib.sha256(
            json.dumps(sanitized_evidence, sort_keys=True).encode("utf-8")
        ).hexdigest()
        rubric_version = str(getattr(pack, "rubric_version", "v1"))
        model_name = self._active_model_name()
        cache_key = hashlib.sha256(
            f"{evidence_hash}|{rubric_version}|{model_name}".encode("utf-8")
        ).hexdigest()

        cached = self.repo.get_llm_cache(cache_key)
        if cached is not None:
            resp_data = cached["response"]
            return LLMResponse(
                claims=resp_data["claims"],
                proposed_decision=resp_data["proposed_decision"],
                reasoning_path=resp_data["reasoning_path"],
                predicted_outcome=resp_data["predicted_outcome"],
                llm_stated_confidence=float(resp_data["llm_stated_confidence"]),
                provider_used=str(cached["provider_used"]),
                raw_text=json.dumps(resp_data),
                criteria_scores=resp_data.get("criteria_scores"),
            )

        llm_resp = self.router.analyze_case(sanitized_case, sanitized_evidence)
        cache_payload = {
            "claims": llm_resp.claims,
            "proposed_decision": llm_resp.proposed_decision,
            "reasoning_path": llm_resp.reasoning_path,
            "predicted_outcome": llm_resp.predicted_outcome,
            "llm_stated_confidence": llm_resp.llm_stated_confidence,
            "criteria_scores": llm_resp.criteria_scores,
        }
        self.repo.save_llm_cache(
            cache_key=cache_key,
            response=cache_payload,
            provider_used=llm_resp.provider_used,
            model_used=model_name,
            rubric_version=rubric_version,
        )
        return llm_resp
