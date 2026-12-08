# Nirnay — Recruitment Domain Pack Design Spec

- **Project Name:** Nirnay (updated across UI wordmark, page title, and documentation).
- **Goal:** Add **Resume Screening & Recruitment** as a second domain pack alongside **Loan Approval**, running on the same deterministic auditing & learning engine.
- **Domain Pack Abstraction (`src/domains/`):**
  - `DomainPack` interface (`base.py`): `domain_id`, `display_name`, `decision_labels`, `positive_outcomes`, `negative_outcomes`, `source_priors`, `required_evidence`, `rubric`, `strip_pii`, `detect_conflicts`, `evaluate_policies`, `attribute_error`, `seed_data`.
  - `LoansPack` (`loans.py`): wraps existing loan logic with zero behavior change.
  - `RecruitmentPack` (`recruitment.py`): Rubric v1 (`Programming 40%`, `Experience 30%`, `Education 15%`, `Communication 15%`), blind-screening PII/institution stripping (`excluded_fields`), unverified `60/100` cap, must-have gate, experience/degree/skill conflicts, append-only `human_reviews`, 6-month outcomes (`Strong`/`Meets` positive; `Below`/`Left` negative), `Override Correct`/`Override Wrong` attribution, and deterministic `Candidate-Facing Summary` (no internal reliability/other candidates/protected fields).
- **LLM & Cache:** `temperature=0` extraction against Rubric v1; cached in SQLite `llm_cache` by `(evidence_hash, rubric_version, model)`. Offline mode uses precomputed fixtures for seeded candidates; pasted resumes require Claude or Gemini.
- **Seed Data:** 2 jobs (`Backend Software Engineer (C++)` main, `Data Analyst` secondary with 4 candidates), 10 synthetic candidates **A–J** (including twin pair **H & I**), and 120 historical hires.
- **UI:** Sidebar Domain Switcher (`Loan Approval` / `Recruitment`, env `DEFAULT_DOMAIN`), Recruitment Dashboard, New Screening, Candidate Ranking (with `Typical AI vs Nirnay` baseline toggle), Audit Trail (Criterion Scorecard + human Confirm/Override), Decision Review (Recruiter Audit View vs Candidate-Facing Summary with HTML/JSON download), and Run Fairness Check.
