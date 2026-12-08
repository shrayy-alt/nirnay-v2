# Nirnay Recruitment Domain Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development.

**Goal:** Add Resume Screening & Recruitment as a second Domain Pack on Nirnay's unified auditing engine while keeping all Loan Approval tests and demos 100% intact and updating the project name to Nirnay.

**Spec:** [2026-12-08-recruitment-domain-design.md](file:///d:/Nirnay%20final/docs/superpowers/specs/2026-12-08-recruitment-domain-design.md)

## Tasks

### Task 1: DomainPack Abstraction, Additive Schema & LoansPack Parity
- **Files:** `src/domains/__init__.py`, `src/domains/base.py`, `src/domains/loans.py`, `src/config.py`, `src/db/schema.sql`, `src/db/repository.py`, `schemas/decision_trace.schema.json`, `src/engine/trace.py`, `src/engine/pipeline.py`
- **Verify:** All 78 existing tests pass with zero loan behavior change.

### Task 2: RecruitmentPack Rules, Blind Screening, LLM Cache, Overrides & Candidate Summary (TDD)
- **Files:** `src/domains/recruitment.py`, `src/llm/base.py`, `src/llm/claude_provider.py`, `src/llm/gemini_provider.py`, `src/llm/mock_provider.py`, `src/llm/router.py`, `tests/test_recruitment_pack.py`
- **Tests:** Weighted match math, unverified `60/100` cap, must-have gate, conflicts (experience, degree, skill vs test), missing evidence, blind-screening (zero excluded fields in LLM prompt), append-only human review events, candidate summary redaction, cache hit, Claude -> Gemini -> Mock fallback.

### Task 3: Recruitment Mock Data Seeder & Fairness Tests (TDD)
- **Files:** `scripts/seed_db.py`, `tests/test_recruitment_seed.py`
- **Data:** 2 jobs, 10 synthetic candidates A–J (including twin pair H & I), 120 historical hires, offline fixtures.
- **Tests:** Cases A–J expected outcomes, twin-pair H & I identical scores/decisions, historical outcomes learning.

### Task 4: Nirnay Rebrand & Multi-Domain UI
- **Files:** `ui/labels.py`, `ui/metrics.py`, `ui/components.py`, `app.py`, `tests/test_ui_metrics.py`, `tests/test_ui_smoke.py`
- **Features:** Project name Nirnay, Sidebar Domain Switcher (`DEFAULT_DOMAIN`), Recruitment Dashboard, New Screening, Candidate Ranking + `Typical AI vs Nirnay` toggle, Criterion Scorecard + Confirm/Override, Decision Review (Recruiter vs Candidate-Facing Summary + HTML/JSON download), Run Fairness Check.

### Task 5: Browser Testing, Screenshots, README & Branch Finish
- **Files:** `README.md`, `docs/screenshots/*.png`
- **Verify:** Cases A–J in Claude/Gemini fallback/Offline modes, Typical AI toggle, Override on G, Decision Review on C, Fairness Check, Simulate Outcomes, Loan domain regression check, `pytest -v`.
