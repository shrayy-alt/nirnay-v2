"""Deterministic offline mock LLM provider."""

from __future__ import annotations

import json
from typing import Any

from src.config import Settings
from src.llm.base import LLMProvider

REQUIRED_EVIDENCE_TYPES = (
    "stated_income",
    "credit_score",
    "bank_inflows",
    "employment_status",
    "fraud_check",
    "income_proof",
)


class MockProvider(LLMProvider):
    """Zero-network deterministic provider that inspects evidence records."""

    name = "mock"

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings

    def health_check(self) -> dict[str, Any]:
        return {
            "provider": self.name,
            "configured": True,
            "status": "ready",
            "model": "deterministic-mock-v1",
        }

    def generate_decision(
        self,
        case: dict[str, Any],
        evidence: list[dict[str, Any]],
        repair_prompt: str | None = None,
    ) -> str:
        del repair_prompt  # Deterministic output is always schema-compliant.
        if str(case.get("domain") or "loans").lower() == "recruitment":
            return self._generate_recruitment_decision(case, evidence)

        by_type: dict[str, dict[str, Any]] = {}
        claims: list[dict[str, Any]] = []
        cited_ids: list[str] = []

        for idx, item in enumerate(evidence, start=1):
            ev_id = str(item.get("evidence_id") or item.get("id") or f"EV-{idx}")
            ev_type = str(item.get("evidence_type") or item.get("source_type") or "unknown")
            content = item.get("content") or {}
            by_type[ev_type] = {"evidence_id": ev_id, "content": content}
            cited_ids.append(ev_id)

            statement, stance, polarity = _summarize_evidence(ev_type, content)
            claims.append(
                {
                    "claim_id": f"C{idx}",
                    "evidence_id": ev_id,
                    "statement": statement,
                    "stance": stance,
                    "polarity": polarity,
                }
            )

        missing_types = [t for t in REQUIRED_EVIDENCE_TYPES if t not in by_type]

        fraud_content = by_type.get("fraud_check", {}).get("content", {})
        fraud_flagged = bool(fraud_content.get("flagged") or fraud_content.get("hit"))

        credit_content = by_type.get("credit_score", {}).get("content", {})
        credit_score = credit_content.get("score", credit_content.get("credit_score", 700))
        dti = credit_content.get("dti", credit_content.get("debt_to_income", 0.30))

        stated_income = by_type.get("stated_income", {}).get("content", {}).get("annual_income")
        bank_income = by_type.get("bank_inflows", {}).get("content", {}).get("annual_inflow")
        itr_income = by_type.get("income_proof", {}).get("content", {}).get("itr_verified_income")

        income_conflict = _has_income_conflict(stated_income, bank_income, itr_income)

        if fraud_flagged or credit_score < 650 or dti > 0.45:
            proposed_decision = "REJECT"
            predicted_outcome = "defaulted"
            confidence = 0.91 if fraud_flagged else 0.84
            summary = "Hard risk signal detected (fraud watchlist or credit/DTI threshold breach)."
        elif income_conflict or missing_types:
            proposed_decision = "ESCALATE_TO_HUMAN"
            predicted_outcome = "defaulted" if income_conflict else "repaid"
            confidence = 0.58 if income_conflict else 0.62
            summary = (
                "Major income discrepancy between stated and verified records."
                if income_conflict
                else f"Missing required evidence: {', '.join(missing_types)}."
            )
        else:
            proposed_decision = "APPROVE"
            predicted_outcome = "repaid"
            confidence = 0.88 if credit_score >= 760 else 0.86
            summary = "All available evidence is consistent with low credit and fraud risk."

        reasoning_path = [
            {
                "step": 1,
                "description": f"Evaluated {len(evidence)} evidence record(s) for {case.get('applicant_name', 'applicant')}.",
                "cited_evidence_ids": cited_ids,
            },
            {
                "step": 2,
                "description": summary,
                "cited_evidence_ids": cited_ids[:3] if cited_ids else [],
            },
        ]

        payload = {
            "claims": claims,
            "proposed_decision": proposed_decision,
            "reasoning_path": reasoning_path,
            "predicted_outcome": predicted_outcome,
            "llm_stated_confidence": round(float(confidence), 4),
        }
        return json.dumps(payload)

    def _generate_recruitment_decision(
        self,
        case: dict[str, Any],
        evidence: list[dict[str, Any]],
    ) -> str:
        if case.get("is_pasted"):
            raise RuntimeError(
                "Offline mode cannot screen unseeded pasted resumes. Configure Claude or Gemini API key."
            )

        claims: list[dict[str, Any]] = []
        cited_ids: list[str] = []
        scores: dict[str, float] = {
            "Programming": 60.0,
            "Experience": 60.0,
            "Education": 60.0,
            "Communication": 60.0,
        }
        if isinstance(case.get("rubric_scores"), dict):
            for k, v in case["rubric_scores"].items():
                if k in scores:
                    scores[k] = float(v)

        coding_failed = False
        work_eligible = True
        edu_mismatch = False
        for idx, item in enumerate(evidence, start=1):
            ev_id = str(item.get("evidence_id") or item.get("id") or f"EV-{idx}")
            ev_type = str(item.get("evidence_type") or item.get("source_type") or "unknown").lower()
            content = item.get("content") or {}
            cited_ids.append(ev_id)

            if isinstance(content.get("rubric_scores"), dict):
                for k, v in content["rubric_scores"].items():
                    if k in scores:
                        scores[k] = float(v)
            if content.get("work_eligibility") is False or content.get("eligible") is False:
                work_eligible = False

            stance, polarity = "supports", "positive"
            statement = f"Reviewed {ev_type} record."
            if ev_type == "coding_test":
                sc = content.get("score")
                passed = content.get("passed")
                if sc is not None:
                    scores["Programming"] = float(sc)
                if passed is False or (isinstance(sc, (int, float)) and float(sc) < 50.0):
                    coding_failed = True
                    stance, polarity = "contradicts", "negative"
                    statement = f"Coding assessment failed with score {sc}."
                else:
                    statement = f"Coding assessment passed with score {sc}."
            elif ev_type == "employment_verification":
                yrs = content.get("verified_years", content.get("years_verified"))
                if isinstance(yrs, (int, float)):
                    scores["Experience"] = min(100.0, 50.0 + float(yrs) * 10.0)
                    statement = f"Employment verification confirmed {yrs} year(s)."
            elif ev_type == "education_verification":
                if content.get("verified_in_registry") is False:
                    edu_mismatch = True
                    scores["Education"] = 25.0
                    stance, polarity = "contradicts", "negative"
                    statement = "Education credential could not be verified in registry."
                else:
                    scores["Education"] = float(content.get("score", 85.0))
                    statement = "Education credential verified in registry."
            elif ev_type == "interview_scorecard":
                comm = content.get("communication_score")
                if isinstance(comm, (int, float)):
                    scores["Communication"] = float(comm)
                statement = f"Interview scorecard reviewed (communication={comm})."

            claims.append(
                {
                    "claim_id": f"C{idx}",
                    "evidence_id": ev_id,
                    "statement": statement,
                    "stance": stance,
                    "polarity": polarity,
                }
            )

        weighted = (
            scores["Programming"] * 0.40
            + scores["Experience"] * 0.30
            + scores["Education"] * 0.15
            + scores["Communication"] * 0.15
        )
        if not work_eligible or coding_failed:
            proposed_decision = "NOT_RECOMMENDED"
            predicted_outcome = "below"
            confidence = 0.85
            summary = "Mandatory eligibility or technical coding requirement not met."
        elif edu_mismatch or weighted < 75.0:
            proposed_decision = "NEEDS_REVIEW"
            predicted_outcome = "meets"
            confidence = 0.65
            summary = "Candidate requires human recruiter review due to borderline or unverified signals."
        else:
            proposed_decision = "RECOMMENDED"
            predicted_outcome = "strong"
            confidence = 0.88
            summary = "Verified evidence supports strong rubric match."

        payload = {
            "claims": claims,
            "proposed_decision": proposed_decision,
            "reasoning_path": [
                {
                    "step": 1,
                    "description": f"Evaluated {len(evidence)} anonymized evidence record(s).",
                    "cited_evidence_ids": cited_ids,
                },
                {
                    "step": 2,
                    "description": summary,
                    "cited_evidence_ids": cited_ids[:3] if cited_ids else [],
                },
            ],
            "predicted_outcome": predicted_outcome,
            "llm_stated_confidence": round(confidence, 4),
            "criteria_scores": scores,
        }
        return json.dumps(payload)


def _summarize_evidence(ev_type: str, content: dict[str, Any]) -> tuple[str, str, str]:
    if ev_type == "fraud_check":
        flagged = bool(content.get("flagged") or content.get("hit"))
        if flagged:
            return "Applicant flagged on fraud/sanctions watchlist.", "contradicts", "negative"
        return "No fraud or watchlist hits found.", "supports", "positive"

    if ev_type == "credit_score":
        score = content.get("score", content.get("credit_score", 0))
        dti = content.get("dti", content.get("debt_to_income", 0.0))
        if score < 650 or dti > 0.45:
            return f"Credit score {score} / DTI {dti:.2f} breaches policy.", "contradicts", "negative"
        return f"Credit score {score} with DTI {dti:.2f} is acceptable.", "supports", "positive"

    if ev_type == "stated_income":
        inc = content.get("annual_income", 0)
        return f"Applicant stated annual income of INR {inc:,}.", "supports", "positive"

    if ev_type == "bank_inflows":
        inc = content.get("annual_inflow", 0)
        return f"Bank statements show annual inflow of INR {inc:,}.", "supports", "positive"

    if ev_type == "income_proof":
        inc = content.get("itr_verified_income", 0)
        return f"ITR verified annual income is INR {inc:,}.", "supports", "positive"

    if ev_type == "employment_status":
        status = content.get("status", "unknown")
        tenure = content.get("tenure_months", 0)
        return f"Employment status '{status}' with {tenure} months tenure.", "supports", "positive"

    return f"Reviewed {ev_type} evidence.", "neutral", "positive"


def _has_income_conflict(
    stated: Any,
    bank: Any,
    itr: Any,
) -> bool:
    if not isinstance(stated, (int, float)) or stated <= 0:
        return False
    for verified in (bank, itr):
        if isinstance(verified, (int, float)) and verified > 0:
            diff_ratio = abs(stated - verified) / max(stated, verified)
            if diff_ratio > 0.25:
                return True
    return False
