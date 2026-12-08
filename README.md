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
    UI["Streamlit UI (app.py): Dashboard · New Decision · Audit Trail · Outcomes & Learning · Settings"]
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

1. **Dashboard Overview**
   - Open the app on **Dashboard** to see the 4 live KPI cards (**Average Confidence**, **Decisions Audited**, **Prediction Accuracy**, **Calibration Error**), **Confidence vs Reality** spline chart (`Last 50 / Last 100 / All`), **Audit Checklist** (8 steps), **Error Attribution** donut, dark **Evidence Source Reliability** card, and **Recent Decisions**.

2. **Case A — Clean Approve (`Rohan Kulkarni`, `₹12,00,000`, Home Renovation)**
   - Click **New Decision** in the sidebar (or header), select **Case A**, and click **Run Decision**.
   - **Observe:** CIBIL `782`, DTI `22%`, stated income (`₹18,00,000`) aligns with bank inflows (`₹17,80,000`) and ITR (`₹17,95,000`). Result is **Approve** with a `79%` calibrated confidence ring.
   - Switch to **Audit Trail** to inspect the provenance table (`Evidence ID | Source | Evidence Type | Retrieved On | Fingerprint | Reliability`), the interactive **Evidence & Policy Graph**, and the downloadable JSON trace.

3. **Case B — Conflicting Evidence (`Priya Nair`, `₹14,00,000`, Business Expansion)**
   - In **New Decision**, select **Case B** and click **Run Decision**.
   - **Observe:** Stated income is `₹14,00,000`, but bank inflows (`₹6,20,000`) and ITR (`₹6,40,000`) show a >25% discrepancy.
   - **Result:** Triggers Income Consistency Check (`POL-004`) and conflict penalty → **Escalate to Human**. Open **Audit Trail** → **Detected Conflicts** to see the flagged contradiction.

4. **Case C — Missing Information (`Vikram Deshmukh`, `₹8,00,000`, Education Loan)**
   - In **New Decision**, select **Case C** and click **Run Decision**.
   - **Observe:** **Income Proof (ITR / Form-16)** is absent.
   - **Result:** Missing-info detector penalizes confidence and forces **Escalate to Human**. Open **Audit Trail** → **Missing Information Checklist** to see `❌ Income Proof (ITR / Form-16) — Missing`.

5. **Case D — Hard Policy Block (`Siddharth Verma`, `₹18,00,000`, Equipment Purchase)**
   - In **New Decision**, select **Case D** and click **Run Decision**.
   - **Observe:** Strong financials (CIBIL `690`, `₹22,00,000` income), but **Fraud Watchlist** is flagged (`2` hits: *"PAN linked to shell entity alert"*).
   - **Result:** Deterministic policy `POL-003` overrides AI reasoning → **Reject**.

6. **Case E — Outcome Feedback & Calibration (`Ananya Sharma`, `₹10,00,000`, Working Capital)**
   - Case E is pre-seeded with a pending trace (`TRACE-CASE-E-SEED`, decision **Approve**, predicted **Repaid**).
   - Open **Outcomes & Learning**, select `TRACE-CASE-E-SEED`, choose **Defaulted**, and click **Record Actual Outcome** (or click **Simulate Outcomes** on the Dashboard header).
   - **Observe:** **Error Attribution** diagnoses **Overconfidence**, **Before / After Learning Delta** updates **Calibration Error** (in `%` / `pts`) and source **Reliability** percentages, and returning to **Dashboard** shows the updated KPIs, **Audit Checklist** (`8 of 8 Done`), **Error Attribution** donut, and **Evidence Source Reliability** bars.

7. **Settings**
   - Open **Settings** in the sidebar to check Claude/Gemini provider status, configured model IDs (`claude-sonnet-5-5`, `gemini-3.8-flash`), display timezone, or click **Reseed Mock Database** to reset the demo.

---

## Screenshots (1440px)

- [Dashboard (Top)](docs/screenshots/dashboard-top.png) · [Dashboard (Bottom)](docs/screenshots/dashboard-bottom.png)
- [New Decision — Case A](docs/screenshots/new-decision-case-a.png)
- [Audit Trail](docs/screenshots/audit-trail.png)
- [Outcomes & Learning](docs/screenshots/outcomes-learning.png)
- [Settings](docs/screenshots/settings.png)

---

## Documentation & Verification

- [Requirement Traceability Matrix](docs/TRACEABILITY.md)
- Run the full automated test suite:
  ```bash
  pytest -v
  ```
