# TrustChain AI UI Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development.

**Goal:** Restyle the TrustChain AI Streamlit app to match `docs/reference/finflow-reference.png` across 5 pages (`Dashboard`, `New Decision`, `Audit Trail`, `Outcomes & Learning`, `Settings`) using `ui/theme.py`, `ui/metrics.py` (TDD), `ui/components.py`, and `app.py`.

**Spec:** [2026-12-08-ui-redesign-design.md](file:///d:/Nirnay%20final/docs/superpowers/specs/2026-12-08-ui-redesign-design.md)

## Tasks

### Task 1: `ui/theme.py` (Design Tokens & Single CSS String)
- **Files:** Create `ui/theme.py`, Test `tests/test_ui_theme.py`
- **Interfaces:** `THEME_CSS: str`, `inject_theme() -> None`, `get_greeting(user_name: str, hour: int | None = None) -> str`

### Task 2: `ui/metrics.py` (TDD Read-Only DB Aggregator)
- **Files:** Create `ui/metrics.py`, Test `tests/test_ui_metrics.py`
- **Interfaces:** `load_dashboard_metrics(repo: NirnayRepository, window: str = "All", search_query: str = "", selected_case_id: str | None = None) -> dict` returning `kpis`, `confidence_vs_reality`, `audit_checklist`, `error_attribution_donut`, `evidence_sources`, `recent_decisions` (safe on empty DB).

### Task 3: `ui/components.py` (Reusable Card & Visual Primitives)
- **Files:** Create `ui/components.py`, Test `tests/test_ui_components.py`
- **Interfaces:** `kpi_card`, `dark_card`, `badge`, `sparkline_svg`, `checklist`, `donut`, `list_row`, `confidence_ring`.

### Task 4: `app.py` (5-Page FinFlow-Styled TrustChain UI)
- **Files:** Modify `app.py`, Modify `tests/test_ui_smoke.py`
- **Interfaces:** Sidebar nav (`Dashboard`, `New Decision`, `Audit Trail`, `Outcomes & Learning`, `Settings`), TrustChain logo tile, LLM Status card, user footer (`DEMO_USER_NAME`), all 5 pages, updated 5-page smoke & label-scan tests.

### Task 5: Browser Testing (`1440px`), Screenshots & README
- **Files:** Create `docs/screenshots/*.png`, Modify `README.md`
- **Verification:** `pytest -v`, 1440px browser walkthrough across all 5 pages + Cases A–E, side-by-side comparison with `docs/reference/finflow-reference.png`.
