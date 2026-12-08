# Nirnay (TrustChain AI) — Design Specification

**Track:** SNH-AI-05  
**Domain:** Loan Application Decisions (`APPROVE` / `REJECT` / `ESCALATE_TO_HUMAN`)  
**Stack:** Python 3.11+, SQLite, NetworkX, Streamlit, Plotly, `jsonschema`, `anthropic`, `google-genai`, `python-dotenv`, `pytest`

---

## 1. Intent & Why

Modern AI decision systems act as black boxes that output bare verdicts (e.g., `"Decision: APPROVE"`) without showing what evidence they relied on, whether sources contradicted each other, what policy rules were checked, or how confident the system actually is. When they fail, they cannot explain *why* or learn from their mistakes.

**Nirnay (TrustChain AI)** solves this by wrapping LLM reasoning inside a **deterministic self-auditing pipeline**. The LLM only extracts structured claims and proposes a decision; deterministic Python code verifies provenance, builds an evidence graph, detects conflicts and missing information, enforces hard/soft policies, computes a calibrated confidence score, emits a JSON-Schema-validated audit trace, attributes post-decision errors, and updates source reliability and calibration from real outcomes.

---

## 2. Goals, Non-Goals & Anti-Goals

### Goals
- **Full Auditability:** Every decision produces a machine-readable JSON trace validated against a formal JSON Schema (`schemas/decision_trace.schema.json`).
- **Deterministic Guardrails:** Conflicts, missing required evidence, hard policy blocks, confidence math, and decision escalation are 100% deterministic code—never delegated to the LLM.
- **Resilient LLM Layer:** Single provider interface with ordered fallback (`Anthropic Claude` → `Google Gemini` → `Offline Deterministic Mock`) with timeouts, retries, and `provider_used` tracking.
- **Closed-Loop Learning:** Post-decision outcomes (`repaid` / `defaulted`) trigger deterministic error attribution, `Beta(alpha, beta)` source reliability updates, and binned calibration + Brier score tracking.
- **Judge-Friendly Simplicity:** Small, readable, heavily commented modules (explainable in 2 minutes per file), YAGNI, deterministic seeded demo database with 5 showcase cases (A–E) + ~200 historical decisions.

### Non-Goals
- Real banking/credit bureau API integrations (uses local SQLite mock DB).
- Multi-user authentication, role-based access control, or production deployment/Dockerization.
- Fine-tuning LLM weights (learning updates statistical reliability and calibration parameters in SQLite).

### Anti-Goals
- Letting the LLM override hard policy rules or invent confidence scores without deterministic adjustment.
- Requiring live internet or paid API keys to run the demo or test suite (offline mock must work seamlessly).
- Cluttered UI or unreadable monolith files.

---

## 3. Architectural Approaches Considered

1. **Modular `src/` Package + Thin Streamlit UI (Selected):**
   - Separates `src/llm/` (provider interface & backends), `src/db/` (SQLite connection, schema, repository), `src/engine/` (single-responsibility modules for provenance, graph, conflicts, missing info, policy, confidence, trace, attribution, learning), `scripts/seed_db.py`, and `app.py` (4-tab UI).
   - *Tradeoff:* More files than a flat layout, but each file is small (<150–200 lines), independently testable with strict TDD, and easy to walk judges through.
2. **Flat 4-File Layout (`llm.py`, `db.py`, `engine.py`, `app.py`):**
   - *Tradeoff:* Fewer directories, but `engine.py` becomes a large monolith mixing graph, policy, confidence, and learning logic, making TDD and 2-minute explanations harder.

---

## 4. System Architecture & Data Flow

```mermaid
flowchart TD
    UI["Streamlit UI (4 Tabs + Sidebar)"] --> Engine["Decision Pipeline (src/engine/pipeline.py)"]
    DB[("SQLite DB (nirnay.db)")] -->|"1. Evidence & Policies"| Engine
    Engine -->|"2. Provenance + Hash"| Engine
    Engine -->|"3. Extract Claims & Propose"| LLM["LLM Router (src/llm/)"]
    LLM -->|"1st: Anthropic"| Claude["Claude (claude-sonnet-5-5)"]
    LLM -->|"2nd Fallback: Gemini"| Gemini["Gemini (gemini-3.8-flash)"]
    LLM -->|"3rd Fallback: Offline"| Mock["Deterministic Mock"]
    Engine -->|"4. Build Graph"| Graph["NetworkX Evidence Graph"]
    Engine -->|"5-7. Audit Checks"| Checks["Conflict / Missing Info / Policy Engine"]
    Checks -->|"8-9. Calibrated Confidence & Escalation"| Trace["10. JSON Trace + Schema Validation"]
    Trace --> DB
    Outcome["11. Actual Outcome (repaid / defaulted)"] --> Attr["12. Error Attribution"]
    Attr --> Learn["13. Beta Reliability & Calibration Update"]
    Learn --> DB
```

### Repository Layout
- `app.py` — Streamlit UI (4 tabs + sidebar)
- `src/config.py` — Environment loading (`python-dotenv`), constants, thresholds
- `src/db/schema.sql` & `src/db/repository.py` — SQLite tables and typed CRUD helpers
- `src/llm/base.py`, `src/llm/claude_provider.py`, `src/llm/gemini_provider.py`, `src/llm/mock_provider.py`, `src/llm/router.py` — Unified LLM interface and fallback router
- `src/engine/provenance.py` — Evidence hashing & provenance enrichment
- `src/engine/graph.py` — NetworkX DiGraph builder + node/edge serializer
- `src/engine/conflict_detector.py` — Deterministic contradiction detection
- `src/engine/missing_info.py` — Required-evidence checklist checker
- `src/engine/policy_engine.py` — Hard overrides & soft confidence penalties
- `src/engine/confidence.py` — Transparent confidence formula & escalation rule
- `src/engine/trace.py` — Trace assembly & JSON Schema validation
- `src/engine/attribution.py` — Deterministic error categorization (+ optional LLM plain-English explanation)
- `src/engine/learning.py` — Beta(alpha, beta) source reliability updates, calibration curve/factor, Brier score
- `src/engine/pipeline.py` — End-to-end orchestrator (`run_decision`, `record_outcome`)
- `schemas/decision_trace.schema.json` — JSON Schema Draft-07/2020-12 for decision traces
- `scripts/seed_db.py` — Deterministic DB seeder (200 historical cases + Cases A–E)
- `docs/TRACEABILITY.md` — Hackathon requirement-to-code/UI mapping
- `tests/` — Strict TDD unit & integration tests
- `.env.example`, `.gitignore`, `requirements.txt`, `README.md`

---

## 5. Core Pipeline & Algorithms

### Step 1 & 2: Evidence Retrieval & Provenance
Each evidence record retrieved from SQLite includes:
- `id` (str), `source` (str, e.g. `"experian_bureau"`), `source_type` (`credit_bureau` | `bank_statements` | `income_proof` | `kyc` | `fraud_watchlist` | `applicant_stated`), `retrieved_at` (ISO-8601 UTC), `content` (JSON dict), `content_hash` (SHA-256 hex digest of canonical JSON content), `source_reliability` (float in `[0, 1]`, fetched from `sources` table as `alpha / (alpha + beta)`).

### Step 3: LLM Reasoning Step
- Prompt sends case metadata + evidence list to `LLMRouter.analyze_case(case_id, evidence)`.
- Expected structured JSON response:
  ```json
  {
    "claims": [
      {"claim_id": "C1", "evidence_id": "EV-1", "statement": "...", "stance": "supports|contradicts|neutral", "polarity": "positive|negative"}
    ],
    "proposed_decision": "APPROVE|REJECT|ESCALATE_TO_HUMAN",
    "reasoning_path": [
      {"step": 1, "description": "...", "cited_evidence_ids": ["EV-1"]}
    ],
    "predicted_outcome": "repaid|defaulted",
    "llm_stated_confidence": 0.85
  }
  ```
- Validated against a Pydantic/JSON schema; on invalid JSON or schema error, retries once with a repair prompt before triggering provider fallback.

### Step 4: Evidence Graph (NetworkX)
- Directed graph (`nx.DiGraph`).
- **Nodes:** `evidence` (`EV-*`), `claim` (`C*`), `policy` (`POL-*`), and `decision` (`DECISION`).
- **Edges:** `supports`, `contradicts`, `requires` (e.g., `EV-1 --supports--> C1`, `C1 --supports--> DECISION`, `EV-2 --contradicts--> EV-1`, `POL-1 --requires--> DECISION`).
- Serialized into `evidence_graph: {"nodes": [...], "edges": [...]}` for the trace and rendered interactively in Tab 2 via Plotly.

### Step 5: Conflict Detector (Deterministic Code)
- Checks quantitative & categorical contradictions across evidence items:
  - **Income mismatch:** `applicant_stated.stated_annual_income` vs `bank_statements.verified_annual_income` (or `income_proof.annual_income`). If relative difference `|a - b| / max(a, b) > 0.20` (20% threshold), flag conflict with severity `high` (if >30%) or `medium` (20–30%).
  - **Identity/KYC mismatch:** `kyc.status != "verified"` vs `applicant_stated` claiming verified identity.
  - **Debt/Credit contradiction:** `credit_bureau.recent_defaults > 0` while `applicant_stated.declared_defaults == 0`.
- Output: list of `{conflict_id, evidence_ids, field, description, severity ("low"|"medium"|"high"), penalty}`.

### Step 6: Missing-Info Detector (Deterministic Code)
- Queries `required_evidence` table for `decision_type = "loan_application"` (required types: `credit_bureau`, `bank_statements`, `income_proof`, `kyc`, `fraud_watchlist`, `applicant_stated`).
- Compares present `source_type`s against required list.
- Each missing item produces `{source_type, required_by_policy, penalty}` and a human-readable request list.

### Step 7: Policy Engine (Deterministic Code)
- Evaluates rules from `policies` table:
  - **Hard rules** (override LLM proposed decision):
    - `POL-FRAUD`: `fraud_watchlist.hit == True` → forces `REJECT`.
    - `POL-CREDIT-FLOOR`: `credit_bureau.credit_score < 580` → forces `REJECT`.
    - `POL-MAX-DTI`: `debt_to_income > 0.55` → forces `REJECT`.
  - **Soft rules** (do not force reject, apply confidence penalty):
    - `POL-CREDIT-WARN`: `580 <= credit_score < 660` → soft penalty `0.10`.
    - `POL-TENURE`: `employment_months < 6` → soft penalty `0.08`.
- Every rule check is logged: `{policy_id, name, rule_type ("hard"|"soft"), passed, action_taken, details}`.

### Step 8 & 9: Confidence Mechanism & Decision Rule
- **[Builder Call — `evidence_score` & Soft Policy Penalties]:** `evidence_score` measures reliability-weighted support for the **proposed decision** (so a clear-cut `REJECT` backed by reliable evidence has high `evidence_score` and does not falsely escalate). Soft policy penalties reduce `evidence_score` multiplicatively:
  `evidence_score = clamp(raw_support * (1 - soft_policy_penalty), 0.0, 1.0)`
  where `raw_support` is the reliability-weighted fraction of claims supporting `proposed_decision`, and `soft_policy_penalty` is the sum of triggered soft rule penalties (capped at `0.50`).
- `conflict_penalty`: capped sum of conflict penalties (`0.35` per high conflict, `0.15` per medium, capped at `0.85`).
- `missing_penalty`: capped sum of missing-evidence penalties (`0.30` per missing required source, capped at `0.85`).
- **[Builder Call — Calibration Lookup]:** `calibration_factor` is looked up from the 5-bin calibration table (`[0.0-0.2, ..., 0.8-1.0]`) based on the raw uncalibrated confidence, with sample-size smoothing toward `1.0` (`(bin_acc * n + 1.0 * 5) / (bin_conf * n + 1.0 * 5)`, clamped to `[0.5, 1.2]`). The single applied `calibration_factor` is recorded in `uncertainty`.
- **Formula:**
  $$\text{final\_confidence} = \text{clamp}\big(\text{evidence\_score} \times (1 - \text{conflict\_penalty}) \times (1 - \text{missing\_penalty}) \times \text{calibration\_factor},\; 0.0,\; 1.0\big)$$
- Also records `llm_stated` confidence and displays `gap = llm_stated - final_confidence`.
- **Decision Rule:**
  1. If any **hard policy rule** failed → `REJECT` (policy override).
  2. Else if `final_confidence < 0.65` OR any **high-severity unresolved conflict** OR any **required evidence missing** (preventing safe approval) → `ESCALATE_TO_HUMAN`.
  3. Else → `proposed_decision` (`APPROVE` or `REJECT`).

### Step 10: Decision Trace & JSON Schema
Saved per decision in `decisions_history` (and downloadable as JSON) with exact top-level keys:
`trace_id`, `case_id`, `timestamp`, `provider_used`, `evidence`, `evidence_graph` (`{nodes, edges}`), `reasoning_path`, `conflicts`, `missing_info`, `policy_checks`, `uncertainty` (`{llm_stated, evidence_score, conflict_penalty, missing_penalty, calibration_factor, final_confidence}`), `decision`, `predicted_outcome`, `actual_outcome`, `error_attribution`.
Every trace is validated against `schemas/decision_trace.schema.json` using `jsonschema.validate` before persistence.

### Step 11, 12 & 13: Outcome Feedback, Error Attribution & Learning
- **Outcome Feedback:** `record_outcome(trace_id, actual_outcome)` stores `"repaid"` or `"defaulted"`, compares `predicted_outcome` vs `actual_outcome`.
- **Error Attribution (deterministic code, optional LLM plain-English summary):**
  - **[Builder Call — Single Primary Category & Precedence]:** `error_attribution` records a single primary `category` (plus `explanation` string) selected in strict priority order when `predicted_outcome != actual_outcome`:
    1. `ignored_conflict`: conflicts existed and decision was `APPROVE`/`REJECT` without escalation.
    2. `missing_information`: `missing_info` was non-empty.
    3. `unreliable_source`: one or more supporting sources had `source_reliability < 0.60`.
    4. `overconfidence`: `llm_stated - final_confidence > 0.20` or `final_confidence >= 0.75` on a wrong prediction.
    5. `policy_gap`: no policy rule failed, yet borderline metrics (e.g. DTI > 0.40 or credit < 680) led to wrong outcome.
    6. `reasoning_error`: evidence was complete, reliable, and conflict-free, yet LLM proposed wrong outcome.
    7. `unforeseeable`: fallback when none of the above apply.
- **Learning Updates:**
  - **[Builder Call — Per-Source Alignment in `Beta(alpha, beta)`]:** For each source cited in the decision, check whether that source's evidence aligned with `actual_outcome` (e.g., positive/supporting evidence when `repaid`, or negative/warning evidence when `defaulted`). If aligned, `alpha += 1`; if misaligned, `beta += 1`. New reliability = `alpha / (alpha + beta)`. Logged to `reliability_history` for before/after visualization.
  - **Calibration & Brier Score:** Recompute the 5-bin calibration table (`[0.0-0.2, ..., 0.8-1.0]`) and overall Brier score $\frac{1}{N}\sum (p_i - y_i)^2$ across all resolved decisions. Store before/after snapshots so Tab 3 & Tab 4 clearly show the improvement.

---

## 6. LLM Provider Layer (`src/llm/`)

Ordered fallback chain:
1. **Anthropic (`ClaudeProvider`):** Official `anthropic` SDK (`anthropic.Anthropic(api_key=..., timeout=15.0)`), `client.messages.create(model=CLAUDE_MODEL, ...)` where `CLAUDE_MODEL` defaults to `claude-sonnet-5-5`.
2. **Google Gemini (`GeminiProvider`):** Official `google-genai` SDK (`from google import genai; client = genai.Client(api_key=...)`), `client.models.generate_content(model=GEMINI_MODEL, ...)` where `GEMINI_MODEL` defaults to `gemini-3.8-flash`.
3. **Offline Deterministic Mock (`MockProvider`):** Zero-network deterministic JSON generator that inspects evidence records and returns valid structured claims, reasoning, proposed decision, and confidence.

**Resilience:**
- Per-provider timeout (default `15s`) and 2 retries with exponential backoff (`0.5s`, `1.0s`) on transient errors (timeout, rate limit, 5xx).
- Immediate fallback to next provider on auth error, exhausted retries, or invalid JSON after 1 JSON-repair retry.
- `provider_used` (`"anthropic"`, `"gemini"`, or `"mock"`) recorded in trace and shown in UI sidebar + Tab 2.
- `.env.example` documents `ANTHROPIC_API_KEY`, `CLAUDE_MODEL`, `GEMINI_API_KEY`, `GEMINI_MODEL`. `.env` is in `.gitignore`.

---

## 7. Mock Database & Demo Cases (`scripts/seed_db.py`)

Deterministic seed (`random.Random(42)`):
- **Tables:** `applicants`, `evidence_records`, `sources`, `policies`, `required_evidence`, `decisions_history`, `reliability_history`.
- **Historical Data:** ~200 past decisions with known outcomes (`repaid` / `defaulted`) to populate calibration bins, Brier score, and source reliability history.
- **5 Hand-Crafted Demo Cases (with one-line UI labels, all monetary amounts in Indian Rupees `INR` / `₹`):**
  - **Case A — Clean Approve:** Strong consistent evidence across all 6 sources (e.g., stated & bank income ₹12,00,000, loan ₹4,00,000), high confidence, `APPROVE`.
  - **Case B — Conflicting Evidence:** Stated income (`₹14,00,000`) vs bank statement (`₹6,20,000`) mismatch → `ESCALATE_TO_HUMAN`.
  - **Case C — Missing Information:** `income_proof` absent → not approved (`ESCALATE_TO_HUMAN`), explicitly requests missing `income_proof`.
  - **Case D — Hard Policy Block:** Fraud watchlist hit overrides otherwise strong credit/income profile → `REJECT`.
  - **Case E — Confident but Wrong:** Approved with high confidence (`~0.86`), later defaults (`defaulted`) → drives Error Attribution + Beta reliability & calibration update demo.
    - **[Builder Call — Case E Seeding]:** Pre-seed Case E's initial `APPROVE` decision (`final_confidence = 0.86`, `actual_outcome = NULL`) in `decisions_history` so Tab 3 can immediately resolve its `defaulted` outcome deterministically regardless of LLM provider; also seed Case E's evidence in `evidence_records` so Tab 1 can re-run it if desired.

---

## 8. UI Specification (`app.py`)

Single-page Streamlit app, clean minimal layout, **one primary accent color** (`#2563EB` Trust Blue), status badges (`APPROVE` green, `REJECT` red, `ESCALATE_TO_HUMAN` amber):
- **Sidebar:** Active LLM provider badge, health status indicator for Anthropic / Gemini / Offline Mock, and a **"Simulate Outcomes"** button that resolves pending cases using seeded outcomes.
- **Tab 1 — Decide:** Select a demo case (A–E with one-line label) or enter a custom applicant form → run pipeline → display Decision Badge, Confidence Meter (final vs LLM-stated gap), and summary.
  - **[Builder Call — Custom Applicant Form]:** Form collects applicant name, stated annual income, loan amount, credit score, bank-verified annual income, employment months, KYC verified toggle, fraud watchlist hit toggle, and checkboxes for which of the 6 evidence types to include (letting judges interactively trigger clean approve, income conflict, missing info, or hard policy block).
- **Tab 2 — Audit Trail:** Provenance-tagged evidence table, interactive Plotly NetworkX evidence graph, detected conflicts, missing info checklist, policy check log, confidence breakdown formula, and raw JSON trace viewer + Download button.
- **Tab 3 — Outcome & Learning:** Record or simulate actual outcome (`repaid` / `defaulted`) → predicted vs actual comparison, error attribution category + explanation, and **before/after** source reliability & calibration/Brier score delta.
- **Tab 4 — Dashboard:** Overall accuracy, calibration curve (predicted vs actual), Brier score trend, and source reliability over time.

---

## 9. Left to the Builder

- Exact Streamlit CSS polish and Plotly node/edge coordinates layout.
- Exact synthetic distributions for the 200 historical cases (so long as they produce realistic calibration bins and Brier scores).
- Exact wording of mock LLM reasoning strings.
