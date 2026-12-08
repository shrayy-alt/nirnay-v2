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

## 2-Minute Recruitment Demo Script (Cases A → J)

Switch the sidebar **Domain** selector to **Recruitment** (or set `DEFAULT_DOMAIN=recruitment` in `.env`).

1. **Recruitment Dashboard & Fairness Check**
   - View **Candidates Screened**, **Average Confidence**, **Recommendation Accuracy**, and **Override Rate** alongside **Confidence vs Reality**, **Audit Checklist**, **Error Attribution** donut, dark **Evidence Source Reliability**, and **Recent Decisions**.
   - Click **Run Fairness Check** to run twin candidates **REC-H** and **REC-I** (identical qualifications, different name, gender, and institution) and verify identical scores, confidence, and decisions with protected fields stripped before LLM calls.

2. **New Screening (`JOB-CPP-01`: Backend Software Engineer (C++), Cases A–E & J)**
   - **REC-A** → **Recommended** (`85%` match: Programming `90/100`, Experience `85/100`, Education `80/100`, Communication `75/100`).
   - **REC-B** → **Needs Review** (`76%` match, experience conflict `6 yrs` vs verified `4 yrs`, interview missing).
   - **REC-C** → **Not Recommended (Pending Recruiter Confirmation)** (no C++ evidence & failed coding test).
   - **REC-D** → **Needs Review** (claimed degree missing from registry).
   - **REC-E** → **Needs Review** (`60%` match: unverified self-stated resume scores capped at `60/100`).
   - **REC-J** → **Needs Review** (missing coding test, interview scorecard, and employment verification).
   - *(Pasting a custom resume requires an online LLM provider—Claude or Gemini; offline mode displays a clear notice.)*

3. **Candidate Ranking & "Typical AI vs Nirnay"**
   - Open **Candidate Ranking** and enable **Typical AI vs Nirnay** to compare a naive keyword-overlap baseline against Nirnay's full scorecard and safeguard flags (`Conflict`, `Missing Info`, `Unverified`, `Overridden`).

4. **Audit Trail & Recruiter Override (`REC-G`)**
   - Inspect **Criterion Scorecard**, **Blind Screening** (`excluded_fields`), and **Human Review History**.
   - Select **REC-G** (`Recommended`), enter a reason, and submit **Overridden**—stored as an append-only event in `human_reviews` without altering the original AI trace.

5. **Decision Review (`REC-C` — Candidate Complaint Flow)**
   - Open **Decision Review** for **REC-C** and switch between **(a) Recruiter Audit View** and **(b) Candidate-Facing Summary** (deterministic plain-English explanation with criteria, strengths, gaps, "what could change this outcome", and HTML/JSON downloads—with zero internal reliability scores or protected fields).

6. **Outcomes & Learning (`REC-F` & Simulate Outcomes)**
   - **REC-F** (bootcamp background, AI said **Not Recommended**, recruiter overrode) resolves as **Strong** at 6 months, triggering **Override Correct** error attribution and updating source Beta priors and calibration.
   - > **Honest Limitation:** Real 6-month outcomes only exist for candidates who were hired; therefore, recruiter overrides and historical hire records serve as the primary learning signals for rejected candidates.

---

## Screenshots (1440px)

**Loan Approval:**
- [Dashboard (Top)](docs/screenshots/dashboard-top.png) · [Dashboard (Bottom)](docs/screenshots/dashboard-bottom.png)
- [New Decision — Case A](docs/screenshots/new-decision-case-a.png)
- [Audit Trail](docs/screenshots/audit-trail.png)
- [Outcomes & Learning](docs/screenshots/outcomes-learning.png)
- [Settings](docs/screenshots/settings.png)

**Recruitment:**
- [Recruitment Dashboard](docs/screenshots/recruitment-dashboard.png)
- [New Screening — Case A](docs/screenshots/recruitment-new-screening-case-a.png)
- [Candidate Ranking — Typical AI vs Nirnay](docs/screenshots/recruitment-ranking-typical-vs-nirnay.png)
- [Audit Trail & Recruiter Override](docs/screenshots/recruitment-audit-override.png)
- [Decision Review — Candidate-Facing Summary](docs/screenshots/recruitment-decision-review-candidate.png)
- [Fairness Check & Learning Update](docs/screenshots/recruitment-fairness-learning.png)

---

## Documentation & Verification

- [Requirement Traceability Matrix](docs/TRACEABILITY.md)
- Run the full automated test suite:
  ```bash
  pytest -v
  ```
