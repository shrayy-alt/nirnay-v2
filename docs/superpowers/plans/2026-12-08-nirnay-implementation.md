# Nirnay (TrustChain AI) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build Nirnay (TrustChain AI), a self-auditing AI loan decision engine (`APPROVE` / `REJECT` / `ESCALATE_TO_HUMAN`) with deterministic auditing, NetworkX evidence graphs, Claude → Gemini → Mock fallback, JSON-Schema-validated traces, post-decision outcome learning, and a 4-tab Streamlit UI.

**Architecture:** Deterministic Python modules under `src/engine/` own provenance, graph construction, conflict/missing-info detection, hard/soft policy rules, confidence math, trace validation, error attribution, and Beta/calibration learning. `src/llm/` isolates LLM extraction and reasoning behind a unified router with automatic fallback, `src/db/` manages SQLite persistence in Indian Rupees (`INR`), and `app.py` provides a clean 4-tab Streamlit UI.

**Architecture Diagram:**

```mermaid
flowchart TD
    UI["app.py (4-Tab Streamlit UI + Sidebar)"] --> Pipeline["src/engine/pipeline.py"]
    Repo["src/db/repository.py (SQLite, INR)"] --> Pipeline
    Pipeline --> Prov["src/engine/provenance.py"]
    Pipeline --> LLM["src/llm/router.py (Claude -> Gemini -> Mock)"]
    Pipeline --> Graph["src/engine/graph.py (NetworkX)"]
    Pipeline --> Audit["conflict_detector / missing_info / policy_engine"]
    Audit --> Conf["src/engine/confidence.py"]
    Conf --> Trace["src/engine/trace.py (JSON Schema)"]
    Trace --> Repo
    Pipeline --> Attr["src/engine/attribution.py"]
    Attr --> Learn["src/engine/learning.py (Beta + Calibration + Brier)"]
    Learn --> Repo
```

**Tech Stack:** Python 3.11+ (3.13.7), SQLite, NetworkX, Streamlit, Plotly, `jsonschema`, `anthropic`, `google-genai`, `python-dotenv`, `pytest`.

**Spec:** [2026-12-08-nirnay-design.md](file:///d:/Nirnay%20final/docs/superpowers/specs/2026-12-08-nirnay-design.md)

## Global Constraints

- Python 3.11+, small readable heavily-commented files (explainable in 2 minutes each), YAGNI.
- All monetary amounts in the database, seeded cases, and UI must be in Indian Rupees (`INR` / `₹`).
- Never hardcode API keys; load via `python-dotenv`, provide `.env.example`, and ignore `.env` in `.gitignore`.
- Default models: `CLAUDE_MODEL=claude-sonnet-5-5`, `GEMINI_MODEL=gemini-3.8-flash`.
- Every decision trace must validate against `schemas/decision_trace.schema.json`.
- Strict TDD for all engine, DB, and LLM router logic.

## Review Focus

1. **Zero income values (`max(stated, bank) == 0`):** `conflict_detector.py` must guard against division by zero and treat `0` vs `0` as no conflict (or `>0` vs `0` as 100% mismatch).
2. **Empty claims or missing all evidence:** `confidence.py` must return `evidence_score = 0.0` without `ZeroDivisionError` and escalate to human.
3. **LLM JSON wrapped in markdown fences (` ```json ... ``` `) or malformed JSON:** `router.py` must strip code fences, retry once with a repair prompt, and fall back to the next provider if still invalid.
4. **Duplicate `record_outcome` on an already-resolved trace:** `pipeline.py` must raise `ValueError` if `actual_outcome` is already set so `Beta(alpha, beta)` updates are never double-counted.
5. **Missing API keys or offline environment:** `ClaudeProvider` and `GeminiProvider` must fail fast cleanly when keys are absent, falling through to `MockProvider` without hanging.

---

### Task 1: Project Scaffolding, Config & JSON Trace Schema

**Files:**
- Create: `requirements.txt`, `.env.example`, `.gitignore`, `src/__init__.py`, `src/config.py`, `schemas/decision_trace.schema.json`
- Test: `tests/test_config_schema.py`

**Interfaces:**
- Produces: `src.config.Settings` (dataclass with `anthropic_api_key`, `claude_model`, `gemini_api_key`, `gemini_model`, `db_path`, `llm_timeout_seconds`, `confidence_threshold`), `src.config.load_settings() -> Settings`, and `schemas/decision_trace.schema.json`.

- [ ] **Step 1: Write the failing test**
  Create `tests/test_config_schema.py` testing:
  - `test_load_settings_defaults`: clears env vars, calls `load_settings()`, asserts `claude_model == "claude-sonnet-5-5"`, `gemini_model == "gemini-3.8-flash"`, `confidence_threshold == 0.65`.
  - `test_trace_schema_is_valid_json_schema`: loads `schemas/decision_trace.schema.json` and calls `jsonschema.Draft7Validator.check_schema(schema)`.

- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest tests/test_config_schema.py -v`
  Expected: FAIL with `ModuleNotFoundError: No module named 'src'`.

- [ ] **Step 3: Create scaffolding, `src/config.py`, and `schemas/decision_trace.schema.json`**
  - `requirements.txt`: `anthropic`, `google-genai`, `python-dotenv`, `networkx`, `streamlit`, `plotly`, `jsonschema`, `pytest`.
  - `.env.example`: `ANTHROPIC_API_KEY=`, `CLAUDE_MODEL=claude-sonnet-5-5`, `GEMINI_API_KEY=`, `GEMINI_MODEL=gemini-3.8-flash`, `NIRNAY_DB_PATH=nirnay.db`.
  - `.gitignore`: `.env`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `nirnay.db`, `.worktrees/`.
  - `src/config.py`: `Settings` dataclass and `load_settings()` using `dotenv.load_dotenv()`.
  - `schemas/decision_trace.schema.json`: Draft-07 schema requiring all 14 trace fields (`trace_id`, `case_id`, `timestamp`, `provider_used`, `evidence`, `evidence_graph`, `reasoning_path`, `conflicts`, `missing_info`, `policy_checks`, `uncertainty`, `decision`, `predicted_outcome`, `actual_outcome`, `error_attribution`).

- [ ] **Step 4: Install dependencies and run tests**
  Run: `pip install -r requirements.txt; pytest tests/test_config_schema.py -v`
  Expected: PASS (2 passed).

- [ ] **Step 5: Commit**
  `git add requirements.txt .env.example .gitignore src/__init__.py src/config.py schemas/decision_trace.schema.json tests/test_config_schema.py && git commit -m "chore: scaffold project config and decision trace schema"`

---

### Task 2: SQLite Schema, Repository & Deterministic INR Seeder

**Files:**
- Create: `src/db/__init__.py`, `src/db/schema.sql`, `src/db/repository.py`, `scripts/seed_db.py`
- Test: `tests/test_db_seed.py`

**Interfaces:**
- Consumes: `src.config.load_settings`
- Produces: `NirnayRepository(db_path: str)` with methods:
  - `init_schema() -> None`
  - `get_case(case_id: str) -> dict | None`
  - `list_cases() -> list[dict]`
  - `create_custom_case(applicant: dict, evidence_items: list[dict]) -> str`
  - `get_evidence_for_case(case_id: str) -> list[dict]`
  - `get_sources() -> dict[str, dict]`
  - `update_source_beta(source_name: str, alpha: float, beta: float, reason: str) -> None`
  - `get_policies() -> list[dict]`
  - `get_required_evidence(decision_type: str = "loan_application") -> list[str]`
  - `save_decision_trace(trace: dict) -> None`
  - `get_decision_trace(trace_id: str) -> dict | None`
  - `get_latest_trace_for_case(case_id: str) -> dict | None`
  - `update_decision_outcome(trace_id: str, actual_outcome: str, error_attribution: dict | None) -> None`
  - `list_resolved_decisions() -> list[dict]`
  - `list_pending_decisions() -> list[dict]`
  - `get_calibration_bins() -> list[dict]`
  - `save_calibration_bins(bins: list[dict]) -> None`
  - `get_reliability_history() -> list[dict]`
  - `seed_database(db_path: str, reset: bool = True) -> None` in `scripts/seed_db.py`

- [ ] **Step 1: Write the failing test**
  Create `tests/test_db_seed.py` testing (using `tmp_path / "test.db"`):
  - `test_seed_creates_demo_cases_and_history`: runs `seed_database(str(db_path))`, asserts cases `CASE-A` through `CASE-E` exist with INR amounts (`currency == "INR"`), `len(list_resolved_decisions()) >= 200`, `CASE-E` has a pending `APPROVE` trace (`actual_outcome is None`, `uncertainty["final_confidence"] == 0.86`).
  - `test_seed_is_deterministic`: seeds two separate temp DBs and asserts identical counts and identical `CASE-A`..`CASE-E` applicant/evidence data.
  - `test_create_custom_case_persists_evidence`: calls `create_custom_case(...)` and verifies `get_evidence_for_case` returns the inserted records.

- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest tests/test_db_seed.py -v`
  Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `schema.sql`, `repository.py`, and `scripts/seed_db.py`**
  - `schema.sql`: tables `applicants`, `sources`, `evidence_records`, `policies`, `required_evidence`, `decisions_history`, `calibration_bins`, `reliability_history`.
  - `repository.py`: parameterized SQLite queries, JSON serialization for `content` and `trace_json`.
  - `scripts/seed_db.py`: `random.Random(42)` deterministic seeder with 6 sources, 5 policies, 6 required evidence types, 200 historical decisions with realistic INR loan amounts (₹1,50,000–₹25,00,000), and Demo Cases A–E (Case A clean approve ₹12,00,000; Case B income conflict ₹14,00,000 stated vs ₹6,20,000 bank; Case C missing `income_proof`; Case D fraud watchlist hit; Case E pre-seeded `APPROVE` at `0.86` with `seeded_outcome = "defaulted"`).

- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest tests/test_db_seed.py -v`
  Expected: PASS (3 passed).

- [ ] **Step 5: Commit**
  `git add src/db/ scripts/seed_db.py tests/test_db_seed.py && git commit -m "feat: add SQLite schema, repository, and deterministic INR seeder"`

---

### Task 3: LLM Provider Layer & Fallback Router

**Files:**
- Create: `src/llm/__init__.py`, `src/llm/base.py`, `src/llm/claude_provider.py`, `src/llm/gemini_provider.py`, `src/llm/mock_provider.py`, `src/llm/router.py`
- Test: `tests/test_llm_router.py`

**Interfaces:**
- Consumes: `src.config.Settings`
- Produces:
  - `LLMResponse` dataclass (`claims: list[dict]`, `proposed_decision: str`, `reasoning_path: list[dict]`, `predicted_outcome: str`, `llm_stated_confidence: float`, `provider_used: str`, `raw_text: str`)
  - `LLMProvider` ABC (`name: str`, `generate_decision(case: dict, evidence: list[dict]) -> str`, `health_check() -> dict`)
  - `LLMRouter(providers: list[LLMProvider] | None = None, settings: Settings | None = None)` with `analyze_case(case: dict, evidence: list[dict]) -> LLMResponse` and `get_health() -> list[dict]`.

- [ ] **Step 1: Write the failing tests**
  Create `tests/test_llm_router.py` covering:
  - `test_claude_failure_falls_back_to_gemini`: injects a mock `ClaudeProvider` raising `RuntimeError("rate limit")` and a mock `GeminiProvider` returning valid JSON; asserts `result.provider_used == "gemini"`.
  - `test_invalid_json_retries_once_then_falls_back`: first provider returns `"not json"` twice (initial + repair); router falls back to next provider and succeeds.
  - `test_markdown_fenced_json_is_parsed`: provider returns ```` ```json\n{...}\n``` ````; router strips fences and parses cleanly (Review Focus #3).
  - `test_missing_keys_fall_through_to_mock`: with empty `ANTHROPIC_API_KEY` and `GEMINI_API_KEY`, router cleanly falls back to `MockProvider` (`provider_used == "mock"`) without hanging (Review Focus #5).
  - `test_mock_provider_handles_cases_a_through_e`: deterministic `MockProvider` returns valid schema-compliant JSON for all 5 demo cases.

- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest tests/test_llm_router.py -v`
  Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `src/llm/` modules**
  - `claude_provider.py`: uses `anthropic.Anthropic(api_key=..., timeout=...)` and `client.messages.create(model=..., max_tokens=1500, messages=...)`.
  - `gemini_provider.py`: uses `from google import genai; client = genai.Client(api_key=...)` and `client.models.generate_content(model=..., contents=...)`.
  - `mock_provider.py`: inspects evidence records deterministically to produce realistic claims, reasoning steps citing evidence IDs, proposed decision, and confidence.
  - `router.py`: 2 retries with exponential backoff (`0.5s`, `1.0s`) on transient errors, 1 JSON-repair retry on invalid JSON/schema, and ordered fallback `Claude -> Gemini -> Mock`.

- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest tests/test_llm_router.py -v`
  Expected: PASS (5 passed).

- [ ] **Step 5: Commit**
  `git add src/llm/ tests/test_llm_router.py && git commit -m "feat: add LLM provider layer with Claude->Gemini->Mock fallback"`

---

### Task 4: Provenance & NetworkX Evidence Graph

**Files:**
- Create: `src/engine/__init__.py`, `src/engine/provenance.py`, `src/engine/graph.py`
- Test: `tests/test_provenance_graph.py`

**Interfaces:**
- Produces:
  - `enrich_provenance(evidence_records: list[dict], sources: dict[str, dict]) -> list[dict]` (computes canonical SHA-256 `content_hash` and attaches `source_reliability = alpha / (alpha + beta)`).
  - `build_evidence_graph(evidence: list[dict], claims: list[dict], conflicts: list[dict], policy_checks: list[dict], final_decision: str) -> dict` returning `{"nodes": [...], "edges": [...]}` built with `networkx.DiGraph`.

- [ ] **Step 1: Write the failing tests**
  Create `tests/test_provenance_graph.py`:
  - `test_provenance_computes_deterministic_sha256_and_reliability`: verifies identical dicts produce identical `content_hash` regardless of key order, and `source_reliability` equals `alpha / (alpha + beta)`.
  - `test_build_evidence_graph_contains_nodes_and_edges`: verifies `evidence`, `claim`, `policy`, and `decision` node types and `supports`, `contradicts`, `requires` edge types are present in the serialized graph.

- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest tests/test_provenance_graph.py -v`
  Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `provenance.py` and `graph.py`**
  - `provenance.py`: `hashlib.sha256(json.dumps(content, sort_keys=True).encode("utf-8")).hexdigest()`.
  - `graph.py`: builds `nx.DiGraph`, adds typed nodes with `id`, `node_type`, `label`, and edges with `source`, `target`, `relation` (`supports` | `contradicts` | `requires`).

- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest tests/test_provenance_graph.py -v`
  Expected: PASS (2 passed).

- [ ] **Step 5: Commit**
  `git add src/engine/__init__.py src/engine/provenance.py src/engine/graph.py tests/test_provenance_graph.py && git commit -m "feat: add provenance hashing and NetworkX evidence graph"`

---

### Task 5: Conflict Detector, Missing-Info Detector & Policy Engine

**Files:**
- Create: `src/engine/conflict_detector.py`, `src/engine/missing_info.py`, `src/engine/policy_engine.py`
- Test: `tests/test_detectors_policy.py`

**Interfaces:**
- Produces:
  - `detect_conflicts(evidence: list[dict], threshold: float = 0.20) -> list[dict]`
  - `detect_missing_info(evidence: list[dict], required_types: list[str]) -> list[dict]`
  - `evaluate_policies(evidence: list[dict], policies: list[dict], proposed_decision: str) -> dict` returning `{"checks": list[dict], "hard_override": str | None, "soft_penalty": float}`.

- [ ] **Step 1: Write the failing tests**
  Create `tests/test_detectors_policy.py`:
  - `test_detect_conflicts_flags_income_mismatch`: ₹14,00,000 stated vs ₹6,20,000 bank → flags `high` severity conflict.
  - `test_detect_conflicts_zero_income_guard`: `0` vs `0` does not raise `ZeroDivisionError`; `500000` vs `0` flags conflict (Review Focus #1).
  - `test_detect_missing_info_flags_absent_income_proof`: missing `income_proof` returns missing item with penalty `0.30`.
  - `test_policy_engine_hard_block_overrides_approve`: `fraud_watchlist.hit == True` overrides `proposed_decision="APPROVE"` with `hard_override="REJECT"`.
  - `test_policy_engine_soft_rule_adds_penalty_without_override`: `credit_score == 620` triggers `POL-CREDIT-WARN` (`soft_penalty == 0.10`, `hard_override is None`).

- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest tests/test_detectors_policy.py -v`
  Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `conflict_detector.py`, `missing_info.py`, and `policy_engine.py`**
  - Implement deterministic checks per Spec Steps 5, 6, and 7.

- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest tests/test_detectors_policy.py -v`
  Expected: PASS (5 passed).

- [ ] **Step 5: Commit**
  `git add src/engine/conflict_detector.py src/engine/missing_info.py src/engine/policy_engine.py tests/test_detectors_policy.py && git commit -m "feat: add deterministic conflict, missing-info, and policy engines"`

---

### Task 6: Confidence Mechanism, Decision Rule & Trace Validator

**Files:**
- Create: `src/engine/confidence.py`, `src/engine/trace.py`
- Test: `tests/test_confidence_trace.py`

**Interfaces:**
- Consumes: `schemas/decision_trace.schema.json`
- Produces:
  - `compute_confidence(evidence: list[dict], claims: list[dict], conflicts: list[dict], missing_info: list[dict], soft_policy_penalty: float, llm_stated: float, calibration_bins: list[dict]) -> dict`
  - `decide_final_action(proposed_decision: str, hard_override: str | None, final_confidence: float, conflicts: list[dict], missing_info: list[dict], threshold: float = 0.65) -> str`
  - `build_and_validate_trace(...) -> dict` (validates against `schemas/decision_trace.schema.json` via `jsonschema.validate`).

- [ ] **Step 1: Write the failing tests**
  Create `tests/test_confidence_trace.py`:
  - `test_confidence_formula_and_escalation`: verifies `final_confidence = clamp(evidence_score * (1 - conflict_penalty) * (1 - missing_penalty) * calibration_factor, 0, 1)` and escalation when `< 0.65` or high conflict or missing info.
  - `test_empty_claims_does_not_divide_by_zero`: `claims=[]` returns `evidence_score == 0.0` and `ESCALATE_TO_HUMAN` (Review Focus #2).
  - `test_trace_validates_against_json_schema`: builds a full trace and asserts `build_and_validate_trace` succeeds; mutating a required field raises `jsonschema.ValidationError`.

- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest tests/test_confidence_trace.py -v`
  Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `confidence.py` and `trace.py`**
  - Implement `compute_confidence`, `decide_final_action`, and `build_and_validate_trace`.

- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest tests/test_confidence_trace.py -v`
  Expected: PASS (3 passed).

- [ ] **Step 5: Commit**
  `git add src/engine/confidence.py src/engine/trace.py tests/test_confidence_trace.py && git commit -m "feat: add confidence math, escalation rule, and trace schema validation"`

---

### Task 7: Error Attribution, Beta Learning & Calibration Engine

**Files:**
- Create: `src/engine/attribution.py`, `src/engine/learning.py`
- Test: `tests/test_attribution_learning.py`

**Interfaces:**
- Produces:
  - `attribute_error(trace: dict, actual_outcome: str) -> dict | None` (returns `None` if `predicted_outcome == actual_outcome`, else `{"category": ..., "explanation": ...}` using priority order `ignored_conflict > missing_information > unreliable_source > overconfidence > policy_gap > reasoning_error > unforeseeable`).
  - `update_source_reliabilities(trace: dict, actual_outcome: str, sources: dict[str, dict]) -> list[dict]` (returns updated `alpha`, `beta`, `before_reliability`, `after_reliability` per cited source).
  - `compute_brier_score(resolved_traces: list[dict]) -> float`
  - `recompute_calibration_bins(resolved_traces: list[dict]) -> list[dict]`

- [ ] **Step 1: Write the failing tests**
  Create `tests/test_attribution_learning.py`:
  - `test_error_attribution_precedence`: tests `ignored_conflict` beats `overconfidence`, and `overconfidence` triggers on Case E (`final_confidence=0.86`, `predicted="repaid"`, `actual="defaulted"`).
  - `test_beta_update_shifts_reliability`: misaligned source increments `beta` and lowers `alpha / (alpha + beta)`; aligned source increments `alpha` and raises it.
  - `test_brier_score_and_calibration_bins`: verifies exact Brier score calculation and 5-bin calibration output.

- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest tests/test_attribution_learning.py -v`
  Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `attribution.py` and `learning.py`**
  - Implement deterministic attribution and Beta/calibration/Brier math.

- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest tests/test_attribution_learning.py -v`
  Expected: PASS (3 passed).

- [ ] **Step 5: Commit**
  `git add src/engine/attribution.py src/engine/learning.py tests/test_attribution_learning.py && git commit -m "feat: add error attribution, Beta reliability, and calibration learning"`

---

### Task 8: End-to-End Pipeline Orchestrator

**Files:**
- Create: `src/engine/pipeline.py`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- Consumes: `NirnayRepository`, `LLMRouter`, `provenance`, `graph`, `conflict_detector`, `missing_info`, `policy_engine`, `confidence`, `trace`, `attribution`, `learning`.
- Produces:
  - `NirnayPipeline(repo: NirnayRepository, router: LLMRouter | None = None, settings: Settings | None = None)`
  - `run_decision(case_id: str) -> dict` (returns validated trace)
  - `record_outcome(trace_id: str, actual_outcome: str) -> dict` (returns `{"trace": ..., "before_brier": ..., "after_brier": ..., "source_updates": [...]}`)
  - `simulate_pending_outcomes() -> list[dict]`

- [ ] **Step 1: Write the failing tests**
  Create `tests/test_pipeline.py` (using temp seeded DB + MockProvider):
  - `test_pipeline_cases_a_through_d`:
    - `CASE-A` → `APPROVE` with high confidence (`>= 0.75`).
    - `CASE-B` → `ESCALATE_TO_HUMAN` with income conflict detected.
    - `CASE-C` → `ESCALATE_TO_HUMAN` with `income_proof` in `missing_info`.
    - `CASE-D` → `REJECT` with `POL-FRAUD` hard override.
  - `test_pipeline_case_e_outcome_learning_and_duplicate_guard`:
    - Resolves pre-seeded `CASE-E` trace with `"defaulted"`, verifies `error_attribution["category"] == "overconfidence"`, source updates returned, and calling `record_outcome` a second time raises `ValueError` (Review Focus #4).

- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest tests/test_pipeline.py -v`
  Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `src/engine/pipeline.py`**
  - Wire all 13 steps cleanly with clear comments.

- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest tests/test_pipeline.py -v`
  Expected: PASS (2 passed).

- [ ] **Step 5: Commit**
  `git add src/engine/pipeline.py tests/test_pipeline.py && git commit -m "feat: add end-to-end NirnayPipeline orchestrator"`

---

### Task 9: Streamlit 4-Tab UI (`app.py`)

**Files:**
- Create: `app.py`, `tests/test_ui_smoke.py`

**Interfaces:**
- Consumes: `NirnayPipeline`, `NirnayRepository`, `seed_database`
- Produces: Single-page Streamlit app with sidebar (LLM provider & health, "Simulate Outcomes" button) and 4 tabs ("Decide", "Audit Trail", "Outcome & Learning", "Dashboard"), formatting all currency in `₹` / INR.

- [ ] **Step 1: Write the failing smoke test**
  Create `tests/test_ui_smoke.py` using `streamlit.testing.v1.AppTest.from_file("app.py")` to verify the app boots cleanly with zero exceptions and renders all 4 tab labels.

- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest tests/test_ui_smoke.py -v`
  Expected: FAIL because `app.py` does not exist.

- [ ] **Step 3: Implement `app.py`**
  - Clean minimal styling with Trust Blue (`#2563EB`) accent, status badges, interactive Plotly NetworkX graph in Tab 2, JSON trace download, before/after learning deltas in Tab 3, and calibration/Brier/reliability charts in Tab 4.

- [ ] **Step 4: Run test and browser-testing verification**
  Run: `pytest tests/test_ui_smoke.py -v`
  Launch Streamlit and use `browser-testing` to screenshot every tab (Tabs 1–4) and verify zero console/UI errors.

- [ ] **Step 5: Commit**
  `git add app.py tests/test_ui_smoke.py && git commit -m "feat: add 4-tab Streamlit UI for Nirnay"`

---

### Task 10: Traceability Matrix, README & Final Verification

**Files:**
- Create: `docs/TRACEABILITY.md`, `README.md`

- [ ] **Step 1: Write `docs/TRACEABILITY.md`**
  Map every hackathon requirement (identify evidence, track provenance, detect conflicts, estimate confidence, identify missing info, machine-readable trace, compare predicted vs actual, update future confidence; decision engine, evidence graph, confidence mechanism, audit trail, outcome feedback, error attribution) to its exact `src/` file, function, and UI tab/element.

- [ ] **Step 2: Write `README.md`**
  Include 3-command setup (`pip install -r requirements.txt`, `python scripts/seed_db.py`, `streamlit run app.py`), 2-minute demo script following Cases A → E, and Mermaid architecture diagram.

- [ ] **Step 3: Run full test suite & verification**
  Run: `pytest -v`
  Expected: All tests pass.

- [ ] **Step 4: Commit**
  `git add docs/TRACEABILITY.md README.md && git commit -m "docs: add requirement traceability matrix and README"`

---

## Self-Review Notes
- **Spec coverage:** All 13 architecture steps, 3-tier LLM fallback, SQLite INR DB + 200 history + Cases A–E, 4-tab UI, `docs/TRACEABILITY.md`, `README.md`, and TDD/browser-testing covered.
- **Type consistency:** `NirnayRepository`, `LLMRouter`, `NirnayPipeline`, `run_decision`, `record_outcome` signatures match across all tasks.
- **Review Focus:** All 5 edge cases have dedicated tests in Tasks 3, 5, 6, and 8.
