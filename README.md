# Nirnay (TrustChain AI — SNH-AI-05)

**Nirnay** is an auditable, self-calibrating AI underwriting decision engine built for Indian lending workflows (INR `₹`). It pairs LLM reasoning (with automatic 3-tier provider fallback: Anthropic Claude → Google Gemini → deterministic Mock) with deterministic provenance hashing, conflict detection, missing-evidence checks, hard/soft policy gates, calibrated confidence estimation, and a closed-loop outcome learning pipeline.

---

## 3-Command Setup

```bash
pip install -r requirements.txt
python scripts/seed_db.py
streamlit run app.py
```

> **Note:** `scripts/seed_db.py` creates `nirnay.db` with 200 historical resolved loans, 6 evidence source Beta priors, 5 underwriting policies (`POL-001`–`POL-005`), and 5 curated demo cases (`CASE-A` through `CASE-E`). Optional API keys (`ANTHROPIC_API_KEY`, `GEMINI_API_KEY`) can be set in `.env`; without them, Nirnay automatically falls back to `MockProvider` so the full demo runs offline.

---

## Architecture

```mermaid
flowchart TD
    UI["Streamlit UI (app.py): Decide · Audit Trail · Outcome & Learning · Dashboard"]
    PIPE["NirnayPipeline (src/engine/pipeline.py)"]
    DB[("SQLite (NirnayRepository)")]

    UI -->|run_decision| PIPE
    UI -->|record_outcome| PIPE
    PIPE <-->|Cases, Evidence, Policies, Priors, Traces| DB

    subgraph Decision Pipeline
        PROV["1. Provenance & SHA-256 Hash (provenance.py)"]
        LLM["2. LLMRouter: Claude -> Gemini -> Mock (router.py)"]
        CONF_DET["3. Conflict Detector (conflict_detector.py)"]
        MISS["4. Missing Info Detector (missing_info.py)"]
        POL["5. Policy Engine POL-001..005 (policy_engine.py)"]
        CONF["6. Calibrated Confidence & Action Gate (confidence.py)"]
        GRAPH["7. NetworkX Evidence Graph (graph.py)"]
        TRACE["8. JSON-Schema Trace Validator (trace.py)"]

        PROV --> LLM --> CONF_DET --> MISS --> POL --> CONF --> GRAPH --> TRACE
    end

    PIPE --> PROV
    TRACE -->|Persist trace_json| DB

    subgraph Outcome & Learning Loop
        ATTR["Error Attribution (attribution.py)"]
        LEARN["Beta Prior & Calibration Bin Update + Brier Score (learning.py)"]
        ATTR --> LEARN
    end

    PIPE --> ATTR
    LEARN -->|Update sources & calibration_bins| DB
```

---

## 2-Minute Demo Script (Cases A → E)

1. **CASE-A — Clean Approval (`Rohan Kulkarni`, `₹12,00,000`, Home Renovation)**
   - In the **Decide** tab, select `CASE-A` and click **Run Decision**.
   - **Observe:** CIBIL `782`, DTI `0.22`, stated income (`₹18,00,000`) aligns with bank inflows (`₹17,80,000`) and ITR (`₹17,95,000`). Result is **APPROVE** with high calibrated confidence.
   - Switch to **Audit Trail** to inspect SHA-256 provenance hashes, the interactive **Evidence & Policy Graph**, and the downloadable JSON trace.

2. **CASE-B — Income Contradiction Escalation (`Priya Nair`, `₹14,00,000`, Business Expansion)**
   - In **Decide**, select `CASE-B` and click **Run Decision**.
   - **Observe:** Stated income is `₹14,00,000`, but bank inflows (`₹6,20,000`) and ITR (`₹6,40,000`) show a >25% discrepancy.
   - **Result:** Triggers `POL-004` (`income_conflict`) and conflict penalty → **ESCALATE_TO_HUMAN**. Open **Audit Trail** → **Detected Conflicts** to see the flagged contradiction.

3. **CASE-C — Missing Evidence Escalation (`Vikram Deshmukh`, `₹8,00,000`, Education Loan)**
   - In **Decide**, select `CASE-C` and click **Run Decision**.
   - **Observe:** `income_proof` (ITR / Form-16) is absent.
   - **Result:** Missing-info detector penalizes confidence and forces **ESCALATE_TO_HUMAN**. Open **Audit Trail** → **Missing Information Checklist** to see `❌ income_proof — Missing`.

4. **CASE-D — Hard Policy Fraud Override (`Siddharth Verma`, `₹18,00,000`, Equipment Purchase)**
   - In **Decide**, select `CASE-D` and click **Run Decision**.
   - **Observe:** Strong financials (CIBIL `690`, `₹22,00,000` income), but `fraud_watchlist` is flagged (`2` hits: *"PAN linked to shell entity alert"*).
   - **Result:** Deterministic policy `POL-003` overrides LLM reasoning → **REJECT**.

5. **CASE-E — Outcome Feedback & Calibration (`Ananya Sharma`, `₹10,00,000`, Working Capital)**
   - `CASE-E` is pre-seeded with a pending trace (`TRACE-CASE-E-SEED`, decision `APPROVE`, predicted `repaid`).
   - Open **Outcome & Learning**, select `TRACE-CASE-E-SEED`, choose `defaulted`, and click **Record Actual Outcome**.
   - **Observe:** **Error Attribution** diagnoses the mismatch, **Before / After Learning Delta** updates the Brier score and source Beta priors, and the **Dashboard** tab reflects the updated calibration bins and reliability charts.

---

## Documentation & Verification

- [Requirement Traceability Matrix](docs/TRACEABILITY.md)
- Run the full automated test suite:
  ```bash
  pytest -v
  ```
