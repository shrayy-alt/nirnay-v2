# TrustChain AI — FinFlow UI Redesign Spec

- **Intent:** Restyle Nirnay / TrustChain AI Streamlit UI to match `docs/reference/finflow-reference.png` (Plus Jakarta Sans, `#FFF9F0` → `#FDEBD2` gradient, `20px` white/dark cards, `#F58A07` orange accent, ~240px white sidebar, 5 pages).
- **Constraints:** UI-only change. Zero changes to engine logic, SQLite schema/columns, trace JSON schema, file names, or env var names (`DEMO_USER_NAME` added as optional display env var, default `"Analyst"`). Whole percentages (`78%`) and readable Title Case text everywhere.
- **Modules:** `ui/theme.py` (CSS tokens), `ui/metrics.py` (TDD read-only DB aggregator), `ui/components.py` (`kpi_card`, `dark_card`, `badge`, `sparkline_svg`, `checklist`, `donut`, `list_row`), `app.py` (5-page sidebar radio: Dashboard, New Decision, Audit Trail, Outcomes & Learning, Settings).
