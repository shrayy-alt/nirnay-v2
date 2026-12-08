# Nirnay Readable Labels Implementation Plan

**Goal:** Apply consistent human-readable labels, whole-percentage numbers, percentage-point deltas, monospace Evidence IDs, and localized timestamps across `app.py` and `README.md` without touching engine, DB, or trace schemas.

**Tech Stack:** Python 3.13, Streamlit 1.67 (`st.column_config`), `zoneinfo`, `pytest`.

## Tasks

1. **Task 1 (`ui/labels.py` & `ui/format.py` via TDD):**
   - Test `tests/test_ui_labels_format.py` first (RED -> GREEN): `humanize()`, no underscores in `COLUMN_LABELS`/`VALUE_LABELS` values, `percent()`, `points()`, `brier_percent()`, `format_datetime()`, `relative_time()`.
2. **Task 2 (`app.py` display-layer refactor + UI scan test):**
   - Apply `ui/labels.py` and `ui/format.py` to Sidebar, all 4 tabs (`Decide`, `Audit Trail`, `Outcome & Learning`, `Dashboard`), Plotly graphs/charts, `st.column_config`, and one-line summary above Raw JSON Trace.
   - Add UI scan test in `tests/test_ui_smoke.py` verifying zero raw `snake_case` or `0.xx` scores in rendered text/dataframes (excluding Raw JSON Trace).
3. **Task 3 (`README.md` + Browser Testing & Verification):**
   - Update `README.md` demo script labels/percentages.
   - Browser-test all tabs across Cases A–E, verify Evidence table headers & values, fix any remaining raw strings, run `pytest -v`, and finish branch.
