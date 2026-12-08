"""Recruitment Screening DomainPack for Nirnay."""

from __future__ import annotations

import copy
import html
import re
from typing import Any

from src.domains.base import DomainPack
from src.engine.learning import cited_evidence_items, safe_float
from src.engine.missing_info import detect_missing_info as core_detect_missing_info

RUBRIC_VERSION = "v1"

DEFAULT_RUBRIC_V1: dict[str, float] = {
    "Programming": 0.40,
    "Experience": 0.30,
    "Education": 0.15,
    "Communication": 0.15,
}

RECRUITMENT_SOURCES: dict[str, dict[str, Any]] = {
    "resume": {
        "display_name": "Candidate Resume",
        "alpha": 5.0,
        "beta": 5.0,
        "tier": "low",
    },
    "portfolio_repos": {
        "display_name": "Portfolio / GitHub Repos",
        "alpha": 7.0,
        "beta": 3.0,
        "tier": "medium",
    },
    "coding_test": {
        "display_name": "Coding Assessment",
        "alpha": 9.0,
        "beta": 1.0,
        "tier": "high",
    },
    "interview_scorecard": {
        "display_name": "Interview Scorecard",
        "alpha": 7.5,
        "beta": 2.5,
        "tier": "medium",
    },
    "employment_verification": {
        "display_name": "Employment Verification",
        "alpha": 9.0,
        "beta": 1.0,
        "tier": "high",
    },
    "education_verification": {
        "display_name": "Education Verification",
        "alpha": 9.0,
        "beta": 1.0,
        "tier": "high",
    },
    "reference_checks": {
        "display_name": "Reference Checks",
        "alpha": 7.0,
        "beta": 3.0,
        "tier": "medium",
    },
}

EXCLUDED_PII_FIELDS: frozenset[str] = frozenset(
    {
        "name",
        "applicant_name",
        "gender",
        "age",
        "dob",
        "date_of_birth",
        "photo",
        "marital_status",
        "religion",
        "caste",
        "address",
        "institution",
        "institution_name",
        "university",
        "college",
    }
)

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

# Maps each rubric criterion to non-resume evidence types that corroborate it.
_CORROBORATING_SOURCES: dict[str, tuple[str, ...]] = {
    "Programming": ("coding_test", "portfolio_repos", "interview_scorecard"),
    "Experience": ("employment_verification", "reference_checks", "interview_scorecard", "portfolio_repos"),
    "Education": ("education_verification",),
    "Communication": ("interview_scorecard", "reference_checks"),
}

_PENDING_HUMAN_REVIEW: dict[str, Any] = {
    "status": "pending_recruiter_confirmation",
    "reviewer": None,
    "action": None,
    "reason": None,
    "timestamp": None,
}


def _collect_sensitive_strings(obj: Any, collected: set[str], excluded: set[str]) -> None:
    """Walk obj to record excluded field names and their string values for redaction."""
    if isinstance(obj, dict):
        for key, val in obj.items():
            key_lower = str(key).lower()
            if key_lower in EXCLUDED_PII_FIELDS:
                excluded.add(key_lower)
                if isinstance(val, str) and len(val.strip()) >= 2:
                    collected.add(val.strip())
            elif key_lower == "email" and isinstance(val, str) and val.strip():
                collected.add(val.strip())
            else:
                _collect_sensitive_strings(val, collected, excluded)
    elif isinstance(obj, list):
        for item in obj:
            _collect_sensitive_strings(item, collected, excluded)


def _redact_string(text: str, sensitive_values: list[str]) -> str:
    """Redact emails and known sensitive values (name, institution) from text."""
    out = _EMAIL_RE.sub("[REDACTED]", text)
    for val in sensitive_values:
        pattern = re.compile(re.escape(val), re.IGNORECASE)
        out = pattern.sub("[REDACTED]", out)
    return out


def _strip_and_redact(obj: Any, sensitive_values: list[str], excluded: set[str]) -> Any:
    """Return a deep copy of obj with excluded keys removed and sensitive strings redacted."""
    if isinstance(obj, dict):
        cleaned: dict[str, Any] = {}
        for key, val in obj.items():
            key_lower = str(key).lower()
            if key_lower in EXCLUDED_PII_FIELDS:
                excluded.add(key_lower)
                continue
            cleaned[key] = _strip_and_redact(val, sensitive_values, excluded)
        return cleaned
    if isinstance(obj, list):
        return [_strip_and_redact(item, sensitive_values, excluded) for item in obj]
    if isinstance(obj, str):
        return _redact_string(obj, sensitive_values)
    return obj


def _corroborated_criteria(evidence: list[dict[str, Any]]) -> set[str]:
    """Return the set of rubric criteria supported by at least one non-resume source."""
    non_resume_types: set[str] = set()
    explicit_criteria: set[str] = set()
    for item in evidence:
        ev_type = str(item.get("evidence_type") or item.get("source_name") or "").lower()
        if ev_type and ev_type != "resume":
            non_resume_types.add(ev_type)
            content = item.get("content") or {}
            if isinstance(content, dict):
                for crit in content.get("supported_criteria") or content.get("criteria") or []:
                    explicit_criteria.add(str(crit))

    corroborated = set(explicit_criteria)
    for criterion, sources in _CORROBORATING_SOURCES.items():
        if any(src in non_resume_types for src in sources):
            corroborated.add(criterion)
    return corroborated


def apply_unverified_cap(
    scores: dict[str, float | int],
    evidence: list[dict[str, Any]],
    cap: float = 60.0,
) -> dict[str, float]:
    """Cap any criterion supported ONLY by self-stated resume evidence at 60/100."""
    corroborated = _corroborated_criteria(evidence)
    capped: dict[str, float] = {}
    for criterion, raw_score in scores.items():
        score_val = float(raw_score)
        if criterion not in corroborated and score_val > cap:
            capped[criterion] = cap
        else:
            capped[criterion] = score_val
    return capped


def compute_overall_match(
    scores: dict[str, float | int],
    rubric: dict[str, float] | None = None,
) -> int:
    """Compute weighted match score rounded to the nearest integer."""
    weights = rubric or DEFAULT_RUBRIC_V1
    total = sum(float(scores.get(crit, 0.0)) * float(w) for crit, w in weights.items())
    return int(round(total))


def _extract_scores_from_evidence(
    evidence: list[dict[str, Any]],
    llm_resp: Any | None = None,
) -> dict[str, float]:
    """Derive criterion scores from LLMResponse or deterministically from evidence."""
    llm_scores = getattr(llm_resp, "criteria_scores", None) if llm_resp is not None else None
    if isinstance(llm_scores, dict) and llm_scores:
        return {k: float(v) for k, v in llm_scores.items()}

    scores: dict[str, float] = {k: 60.0 for k in DEFAULT_RUBRIC_V1}
    for item in evidence:
        ev_type = str(item.get("evidence_type") or item.get("source_name") or "").lower()
        content = item.get("content") or {}
        if not isinstance(content, dict):
            continue
        if isinstance(content.get("rubric_scores"), dict):
            for k, v in content["rubric_scores"].items():
                if k in scores:
                    scores[k] = float(v)
        if ev_type == "coding_test" and content.get("score") is not None:
            scores["Programming"] = float(content["score"])
        elif ev_type == "employment_verification" and content.get("verified_years") is not None:
            yrs = float(content["verified_years"])
            scores["Experience"] = min(100.0, 50.0 + yrs * 10.0)
        elif ev_type == "education_verification":
            verified = content.get("verified_in_registry")
            if verified is True:
                scores["Education"] = float(content.get("score", 85.0))
            elif verified is False:
                scores["Education"] = 25.0
        elif ev_type == "interview_scorecard" and content.get("communication_score") is not None:
            scores["Communication"] = float(content["communication_score"])
    return scores


class RecruitmentPack(DomainPack):
    """DomainPack for blind, auditable resume screening and candidate evaluation."""

    domain_id: str = "recruitment"
    display_name: str = "Recruitment Screening"
    decision_type: str = "recruitment_screening"
    positive_outcomes: tuple[str, ...] = ("strong", "meets")
    negative_outcomes: tuple[str, ...] = ("below", "left_early")
    valid_outcomes: tuple[str, ...] = ("strong", "meets", "below", "left_early")
    decision_labels: dict[str, str] = {
        "RECOMMENDED": "Recommended",
        "NEEDS_REVIEW": "Needs Review",
        "NOT_RECOMMENDED": "Not Recommended",
    }
    rubric_version: str = RUBRIC_VERSION
    rubric: dict[str, float] = dict(DEFAULT_RUBRIC_V1)

    def prepare_for_llm(
        self,
        case: dict[str, Any],
        evidence: list[dict[str, Any]],
    ) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
        """Strip protected PII/institution fields and redact sensitive strings before LLM calls."""
        sensitive_set: set[str] = set()
        excluded_set: set[str] = set()
        _collect_sensitive_strings(case, sensitive_set, excluded_set)
        _collect_sensitive_strings(evidence, sensitive_set, excluded_set)

        # Sort longest-first so full names redact before partial tokens if any.
        sensitive_values = sorted(sensitive_set, key=len, reverse=True)
        sanitized_case = _strip_and_redact(copy.deepcopy(case), sensitive_values, excluded_set)
        sanitized_evidence = _strip_and_redact(copy.deepcopy(evidence), sensitive_values, excluded_set)
        return sanitized_case, sanitized_evidence, sorted(excluded_set)

    def detect_conflicts(
        self, evidence: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Detect experience, degree, and skill-vs-coding-test contradictions."""
        conflicts: list[dict[str, Any]] = []
        by_type: dict[str, dict[str, Any]] = {}
        for idx, item in enumerate(evidence, start=1):
            ev_type = str(item.get("evidence_type") or item.get("source_name") or "").lower()
            if ev_type and ev_type not in by_type:
                by_type[ev_type] = {
                    "evidence_id": str(item.get("evidence_id") or f"EV-{idx}"),
                    "content": item.get("content") or {},
                }

        resume = by_type.get("resume")
        emp_ver = by_type.get("employment_verification")
        edu_ver = by_type.get("education_verification")
        coding_test = by_type.get("coding_test")

        # 1. Experience mismatch (> 1 year difference)
        if resume and emp_ver:
            res_yrs = resume["content"].get("years_experience", resume["content"].get("experience_years"))
            ver_yrs = emp_ver["content"].get("verified_years", emp_ver["content"].get("years_verified"))
            if isinstance(res_yrs, (int, float)) and isinstance(ver_yrs, (int, float)):
                if abs(float(res_yrs) - float(ver_yrs)) > 1.0:
                    conflicts.append(
                        {
                            "conflict_id": "CONF-REC-EXP",
                            "conflict_type": "experience_mismatch",
                            "severity": "high",
                            "penalty": 0.35,
                            "evidence_a": resume["evidence_id"],
                            "evidence_b": emp_ver["evidence_id"],
                            "evidence_ids": [resume["evidence_id"], emp_ver["evidence_id"]],
                            "description": (
                                f"Resume claims {res_yrs} yr(s) experience, but employment "
                                f"verification confirms {ver_yrs} yr(s)."
                            ),
                        }
                    )

        # 2. Degree mismatch (verified_in_registry == False)
        if edu_ver and edu_ver["content"].get("verified_in_registry") is False:
            ev_ids = [edu_ver["evidence_id"]]
            if resume:
                ev_ids.insert(0, resume["evidence_id"])
            conflicts.append(
                {
                    "conflict_id": "CONF-REC-EDU",
                    "conflict_type": "degree_mismatch",
                    "severity": "high",
                    "penalty": 0.35,
                    "evidence_a": ev_ids[0],
                    "evidence_b": edu_ver["evidence_id"],
                    "evidence_ids": ev_ids,
                    "description": "Education verification failed: degree not verified in registry.",
                }
            )

        # 3. Skill vs coding test contradiction
        if resume and coding_test:
            claimed_raw = resume["content"].get("skills") or resume["content"].get("core_skills") or []
            claimed_lower = {str(s).strip().lower() for s in claimed_raw}
            core_lang = str(resume["content"].get("core_language") or "").strip().lower()
            if core_lang:
                claimed_lower.add(core_lang)

            test_lang = str(coding_test["content"].get("language") or "").strip().lower()
            test_passed = coding_test["content"].get("passed")
            test_score = coding_test["content"].get("score")
            failed_test = (test_passed is False) or (
                isinstance(test_score, (int, float)) and float(test_score) < 50.0
            )
            if failed_test and (not test_lang or test_lang in claimed_lower):
                conflicts.append(
                    {
                        "conflict_id": "CONF-REC-SKILL",
                        "conflict_type": "skill_test_contradiction",
                        "severity": "high",
                        "penalty": 0.35,
                        "evidence_a": resume["evidence_id"],
                        "evidence_b": coding_test["evidence_id"],
                        "evidence_ids": [resume["evidence_id"], coding_test["evidence_id"]],
                        "description": (
                            f"Candidate claimed {test_lang or 'core skill'} proficiency on resume "
                            f"but scored {test_score} (passed={test_passed}) on coding test."
                        ),
                    }
                )

        return conflicts

    def detect_missing_info(
        self,
        evidence: list[dict[str, Any]],
        required_types: list[str],
    ) -> list[dict[str, Any]]:
        """Compare present evidence types against required types."""
        return core_detect_missing_info(evidence, required_types, penalty_per_item=0.25)

    def evaluate_policies(
        self,
        evidence: list[dict[str, Any]],
        policies: list[dict[str, Any]],
        proposed_decision: str,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Evaluate blind screening, unverified cap, must-have gate, and conflict policies."""
        del proposed_decision, policies
        case = kwargs.get("case") or {}
        llm_resp = kwargs.get("llm_resp")
        excluded_fields = kwargs.get("excluded_fields") or []
        conflicts = kwargs.get("conflicts")
        if conflicts is None:
            conflicts = self.detect_conflicts(evidence)

        raw_scores = kwargs.get("scores") or _extract_scores_from_evidence(evidence, llm_resp)
        capped_scores = apply_unverified_cap(raw_scores, evidence)
        capped_criteria = [
            k for k in raw_scores if float(capped_scores.get(k, 0)) < float(raw_scores[k])
        ]

        # Must-have gate evaluation
        must_haves = [str(m).strip().lower() for m in (case.get("must_haves") or [])]
        must_have_failures: list[str] = []
        claimed_skills: set[str] = set()
        work_eligible: bool | None = None
        coding_failed = False
        failed_lang = ""

        for item in evidence:
            ev_type = str(item.get("evidence_type") or item.get("source_name") or "").lower()
            content = item.get("content") or {}
            if not isinstance(content, dict):
                continue
            if "work_eligibility" in content:
                work_eligible = bool(content["work_eligibility"])
            elif "eligible" in content:
                work_eligible = bool(content["eligible"])
            for s in content.get("skills") or content.get("core_skills") or []:
                claimed_skills.add(str(s).strip().lower())
            if ev_type == "coding_test":
                score = content.get("score")
                if content.get("passed") is False or (isinstance(score, (int, float)) and float(score) < 40.0):
                    coding_failed = True
                    failed_lang = str(content.get("language") or "").strip().lower()

        if work_eligible is False:
            must_have_failures.append("work_eligibility=False")

        for req in must_haves:
            if req == "work_eligibility":
                continue
            if req not in claimed_skills and (not failed_lang or req == failed_lang):
                must_have_failures.append(f"missing_must_have:{req}")
            elif coding_failed and (not failed_lang or req == failed_lang):
                must_have_failures.append(f"failed_must_have_test:{req}")

        if coding_failed and not must_have_failures and not must_haves:
            must_have_failures.append("coding_test_failed")

        hard_override: str | None = "NOT_RECOMMENDED" if must_have_failures else None
        soft_penalty = 0.10 if capped_criteria else 0.0

        ev_ids = [str(item.get("evidence_id") or f"EV-{i}") for i, item in enumerate(evidence, 1)]
        checks: list[dict[str, Any]] = [
            {
                "policy_id": "POL-REC-BLIND",
                "name": "Blind Screening PII & Institution Redaction",
                "kind": "hard",
                "passed": True,
                "action": "PASS",
                "details": (
                    f"Stripped {len(excluded_fields)} protected/identifying field(s) before LLM call."
                ),
                "evidence_ids": ev_ids,
            },
            {
                "policy_id": "POL-REC-UNVERIFIED",
                "name": "Unverified Self-Stated Resume Cap (60/100)",
                "kind": "soft",
                "passed": not bool(capped_criteria),
                "action": "SOFT_PENALTY" if capped_criteria else "PASS",
                "details": (
                    f"Capped unverified criteria at 60/100: {', '.join(capped_criteria)}."
                    if capped_criteria
                    else "All scored criteria corroborated by non-resume evidence."
                ),
                "evidence_ids": ev_ids,
            },
            {
                "policy_id": "POL-REC-MUST-HAVE",
                "name": "Must-Have Requirements Gate",
                "kind": "hard",
                "passed": not bool(must_have_failures),
                "action": "NOT_RECOMMENDED" if must_have_failures else "PASS",
                "details": (
                    f"Must-have requirement(s) failed: {', '.join(must_have_failures)}."
                    if must_have_failures
                    else "All mandatory job requirements satisfied."
                ),
                "evidence_ids": ev_ids,
            },
            {
                "policy_id": "POL-REC-CONFLICT",
                "name": "Cross-Source Evidence Conflict Check",
                "kind": "soft",
                "passed": not bool(conflicts),
                "action": "NEEDS_REVIEW" if conflicts else "PASS",
                "details": (
                    f"Detected {len(conflicts)} cross-source conflict(s) requiring review."
                    if conflicts
                    else "No cross-source contradictions detected."
                ),
                "evidence_ids": ev_ids,
            },
        ]

        rubric = case.get("rubric") if isinstance(case.get("rubric"), dict) else self.rubric
        overall_match = compute_overall_match(capped_scores, rubric)

        return {
            "checks": checks,
            "hard_override": hard_override,
            "soft_penalty": soft_penalty,
            "capped_scores": capped_scores,
            "capped_criteria": capped_criteria,
            "overall_match": overall_match,
            "rubric": rubric,
        }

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
        """Apply deterministic policy overrides and review escalation for recruitment."""
        del kwargs
        if hard_override:
            return str(hard_override)

        has_high_conflict = any(
            str(c.get("severity") or "").lower() == "high" for c in conflicts
        )
        if final_confidence < threshold or has_high_conflict or bool(missing_info):
            return "NEEDS_REVIEW"

        if proposed_decision in self.decision_labels:
            return proposed_decision
        return "NEEDS_REVIEW"

    def attribute_error(
        self,
        trace: dict[str, Any],
        actual_outcome: str,
    ) -> dict[str, Any] | None:
        """Assign primary error category for resolved recruitment predictions."""
        human_review = trace.get("human_review") or {}
        if isinstance(human_review, dict) and human_review.get("action") == "overridden":
            if actual_outcome in self.positive_outcomes:
                return {
                    "category": "override_correct",
                    "explanation": (
                        f"Recruiter overrode AI decision ({trace.get('decision')}) and "
                        f"candidate achieved positive outcome '{actual_outcome}'."
                    ),
                }
            return {
                "category": "override_wrong",
                "explanation": (
                    f"Recruiter overrode AI decision ({trace.get('decision')}) and "
                    f"candidate had negative outcome '{actual_outcome}'."
                ),
            }

        predicted = trace.get("predicted_outcome")
        if predicted == actual_outcome:
            return None

        conflicts = trace.get("conflicts") or []
        decision = str(trace.get("decision") or "")
        missing_info = trace.get("missing_info") or []
        evidence = trace.get("evidence") or []

        if conflicts and decision in ("RECOMMENDED", "NOT_RECOMMENDED"):
            return {
                "category": "ignored_conflict",
                "explanation": (
                    f"{len(conflicts)} conflict(s) existed, yet candidate was marked {decision}."
                ),
            }

        if missing_info:
            return {
                "category": "missing_information",
                "explanation": (
                    f"Screening ran with missing evidence: {', '.join(str(m) for m in missing_info)}."
                ),
            }

        cited_items = cited_evidence_items(trace)
        low_rel = [
            ev
            for ev in cited_items
            if ev.get("source_reliability") is not None
            and safe_float(ev.get("source_reliability"), 1.0) < 0.60
        ]
        if low_rel:
            names = ", ".join(
                str(ev.get("source_name") or ev.get("evidence_id") or "unknown")
                for ev in low_rel
            )
            return {
                "category": "unreliable_source",
                "explanation": f"Supporting source(s) had reliability below 0.60 ({names}).",
            }

        uncertainty = trace.get("uncertainty") or {}
        llm_stated = safe_float(uncertainty.get("llm_stated"), 0.0)
        final_conf = safe_float(uncertainty.get("final_confidence"), 0.0)
        if (llm_stated - final_conf) > 0.20 or final_conf >= 0.75:
            return {
                "category": "overconfidence",
                "explanation": (
                    f"Predicted '{predicted}' with high confidence "
                    f"(final={final_conf:.2f}, llm_stated={llm_stated:.2f}), "
                    f"but actual outcome was '{actual_outcome}'."
                ),
            }

        policy_checks = trace.get("policy_checks") or []
        all_passed = all(bool(p.get("passed", True)) for p in policy_checks)
        scores = trace.get("scores") or {}
        borderline = any(safe_float(v, 100.0) < 70.0 for v in scores.values()) if scores else False
        if all_passed and borderline:
            return {
                "category": "rubric_gap",
                "explanation": "All policies passed, but borderline rubric scores preceded an incorrect outcome.",
            }

        return {
            "category": "unforeseeable",
            "explanation": (
                f"Outcome '{actual_outcome}' diverged from '{predicted}' "
                "despite no single identifiable attribution trigger."
            ),
        }

    def build_trace_extras(
        self,
        *,
        case: dict[str, Any],
        evidence: list[dict[str, Any]],
        llm_resp: Any,
        policy_result: dict[str, Any],
        excluded_fields: list[str],
    ) -> dict[str, Any]:
        """Build recruitment-specific trace fields including pending human_review for rejections."""
        del llm_resp
        docs = [
            str(item.get("evidence_type") or item.get("source_name") or "unknown")
            for item in evidence
        ]
        scores = policy_result.get("capped_scores") or {}
        rubric = policy_result.get("rubric") or self.rubric
        overall_match = policy_result.get("overall_match")
        if overall_match is None and scores:
            overall_match = compute_overall_match(scores, rubric)

        final_decision = policy_result.get("final_decision") or policy_result.get("hard_override")
        human_review = dict(_PENDING_HUMAN_REVIEW) if final_decision == "NOT_RECOMMENDED" else None

        return {
            "domain": self.domain_id,
            "job_id": case.get("job_id"),
            "rubric_version": self.rubric_version,
            "documents_evaluated": docs,
            "criteria_used": list(rubric.keys()),
            "scores": scores,
            "capped_criteria": policy_result.get("capped_criteria") or [],
            "overall_match": overall_match,
            "excluded_fields": list(excluded_fields),
            "human_review": human_review,
        }


def build_candidate_summary(
    trace: dict[str, Any],
    human_reviews: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a deterministic, PII-free, candidate-facing explanation summary."""
    pack = RecruitmentPack()
    raw_decision = str(trace.get("decision") or "NEEDS_REVIEW")
    decision_label = pack.decision_labels.get(raw_decision, raw_decision)

    scores: dict[str, float] = {
        str(k): float(v) for k, v in (trace.get("scores") or {}).items()
    }
    criteria_names = trace.get("criteria_used") or list(DEFAULT_RUBRIC_V1.keys())
    criteria_used = [
        {
            "criterion": crit,
            "weight": DEFAULT_RUBRIC_V1.get(crit, 0.0),
            "score": scores.get(crit),
        }
        for crit in criteria_names
    ]

    strengths: list[str] = []
    gaps: list[str] = []
    for crit in criteria_names:
        val = scores.get(crit)
        if val is None:
            continue
        if val >= 75.0:
            strengths.append(f"{crit}: strong performance ({val:.0f}/100).")
        else:
            gaps.append(f"{crit}: below target threshold ({val:.0f}/100).")

    capped = trace.get("capped_criteria") or []
    missing_info = trace.get("missing_info") or []
    missing_or_unverified: list[str] = []
    for item in missing_info:
        missing_or_unverified.append(f"Missing document: {str(item).replace('_', ' ')}.")
    for crit in capped:
        missing_or_unverified.append(
            f"{crit} was supported only by self-stated resume details and capped at 60/100 until verified."
        )

    uncertainty = trace.get("uncertainty") or {}
    final_conf = safe_float(uncertainty.get("final_confidence"), 0.5)
    what_could_change: list[dict[str, Any]] = []
    if missing_info:
        per_item_gain = round(min(0.25 * len(missing_info), 1.0 - final_conf) / len(missing_info), 2)
        for item in missing_info:
            what_could_change.append(
                {
                    "action": f"Submit verified {str(item).replace('_', ' ')}.",
                    "estimated_confidence_gain": max(0.05, per_item_gain),
                }
            )
    if capped:
        what_could_change.append(
            {
                "action": f"Provide third-party verification for: {', '.join(capped)}.",
                "estimated_confidence_gain": 0.15,
            }
        )
    if not what_could_change and raw_decision != "RECOMMENDED":
        what_could_change.append(
            {
                "action": "Complete technical reassessment or recruiter review.",
                "estimated_confidence_gain": 0.10,
            }
        )

    if human_reviews:
        latest_rev = human_reviews[-1]
        human_review_status = str(latest_rev.get("status") or latest_rev.get("action") or "reviewed")
    else:
        hr = trace.get("human_review") or {}
        human_review_status = str(hr.get("status") or "not_required")

    return {
        "case_id": trace.get("case_id"),
        "trace_id": trace.get("trace_id"),
        "decision": decision_label,
        "overall_match": trace.get("overall_match"),
        "criteria_used": criteria_used,
        "strengths": strengths,
        "gaps": gaps,
        "missing_or_unverified": missing_or_unverified,
        "what_could_change_outcome": what_could_change,
        "human_review_status": human_review_status,
    }


def render_candidate_summary_html(summary: dict[str, Any]) -> str:
    """Render a candidate-facing summary dictionary as a clean HTML document."""
    decision = html.escape(str(summary.get("decision") or ""))
    overall = html.escape(str(summary.get("overall_match") or "N/A"))
    review_status = html.escape(str(summary.get("human_review_status") or ""))

    def _li(items: list[str], empty_msg: str) -> str:
        if not items:
            return f"<li>{html.escape(empty_msg)}</li>"
        return "".join(f"<li>{html.escape(str(x))}</li>" for x in items)

    criteria_rows = "".join(
        f"<tr><td>{html.escape(str(c.get('criterion')))}</td>"
        f"<td>{int(float(c.get('weight', 0)) * 100)}%</td>"
        f"<td>{html.escape(str(c.get('score') if c.get('score') is not None else 'N/A'))}</td></tr>"
        for c in summary.get("criteria_used") or []
    )
    change_items = [
        f"{item.get('action')} (+{int(float(item.get('estimated_confidence_gain', 0)) * 100)}% confidence)"
        for item in summary.get("what_could_change_outcome") or []
    ]

    return (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        "<title>Nirnay Candidate Summary</title>"
        "<style>body{font-family:system-ui,sans-serif;max-width:720px;margin:2rem auto;line-height:1.5;color:#1f2937}"
        "table{width:100%;border-collapse:collapse;margin:1rem 0}th,td{border:1px solid #d1d5db;padding:8px;text-align:left}"
        "</style></head><body>"
        f"<h1>Application Screening Summary</h1>"
        f"<p><strong>Status:</strong> {decision} &nbsp;|&nbsp; "
        f"<strong>Overall Match:</strong> {overall}/100 &nbsp;|&nbsp; "
        f"<strong>Human Review:</strong> {review_status}</p>"
        "<h2>Criteria Evaluated</h2>"
        f"<table><thead><tr><th>Criterion</th><th>Weight</th><th>Score</th></tr></thead><tbody>{criteria_rows}</tbody></table>"
        f"<h2>Strengths</h2><ul>{_li(summary.get('strengths') or [], 'None noted.')}</ul>"
        f"<h2>Areas to Strengthen</h2><ul>{_li(summary.get('gaps') or [], 'No major gaps noted.')}</ul>"
        f"<h2>Missing or Unverified Information</h2><ul>{_li(summary.get('missing_or_unverified') or [], 'All required items verified.')}</ul>"
        f"<h2>What Could Change This Outcome</h2><ul>{_li(change_items, 'No further actions needed.')}</ul>"
        "</body></html>"
    )
