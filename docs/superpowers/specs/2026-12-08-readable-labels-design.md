# Nirnay Readable Labels — Short Design Spec

- **Intent:** Replace raw `snake_case` identifiers, `0.xx` decimal scores, and UTC ISO timestamps in the UI with human-readable labels, whole-percentage scores, percentage-point deltas, and localized timestamps (`Asia/Kolkata` default).
- **Constraint:** Display-layer change only. Zero changes to engine logic, SQLite schema/stored data, JSON trace schema, file names, or env var names.
- **Approach:** Centralize all display text in `ui/labels.py` (`COLUMN_LABELS`, `VALUE_LABELS`, `TOOLTIPS`, `humanize()`) and all number/date formatting in `ui/format.py` (`percent()`, `points()`, `brier_percent()`, `format_datetime()`, `relative_time()`). Update `app.py` and `README.md` to consume these helpers exclusively.
- **Exceptions:** Raw JSON Trace viewer & downloaded JSON file remain machine-readable with original keys, preceded by a one-line human summary (`"Decision: Approve, Confidence: 78%"`).
