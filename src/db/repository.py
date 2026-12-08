"""SQLite repository for Nirnay."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any
from uuid import uuid4


SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class NirnayRepository:
    """Parameterized SQLite repository for applicants, evidence, policies, and traces."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def init_schema(self) -> None:
        """Create database tables if they do not exist."""
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        with self._connect() as conn:
            conn.executescript(schema_sql)

    def get_case(self, case_id: str) -> dict[str, Any] | None:
        """Fetch a single applicant case by ID."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM applicants WHERE case_id = ?",
                (case_id,),
            ).fetchone()
        return dict(row) if row else None

    def list_cases(self) -> list[dict[str, Any]]:
        """List all applicant cases, demo cases first."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM applicants ORDER BY is_demo DESC, case_id ASC"
            ).fetchall()
        return [dict(r) for r in rows]

    def create_custom_case(
        self, applicant: dict[str, Any], evidence_items: list[dict[str, Any]]
    ) -> str:
        """Persist a new custom applicant and associated evidence items."""
        case_id = str(
            applicant.get("case_id") or f"CASE-CUSTOM-{uuid4().hex[:8].upper()}"
        )
        created_at = str(applicant.get("created_at") or _utc_now_iso())

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO applicants (
                    case_id, applicant_name, requested_amount, currency,
                    purpose, seeded_outcome, is_demo, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    case_id,
                    applicant["applicant_name"],
                    float(applicant["requested_amount"]),
                    str(applicant.get("currency") or "INR"),
                    str(applicant.get("purpose") or "Personal Loan"),
                    applicant.get("seeded_outcome"),
                    int(applicant.get("is_demo", 0)),
                    created_at,
                ),
            )
            for item in evidence_items:
                evidence_id = str(
                    item.get("evidence_id") or f"EV-{uuid4().hex[:10].upper()}"
                )
                content = item["content"]
                content_json = (
                    content if isinstance(content, str) else json.dumps(content)
                )
                conn.execute(
                    """
                    INSERT INTO evidence_records (
                        evidence_id, case_id, source_name, evidence_type, content, timestamp
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        evidence_id,
                        case_id,
                        item["source_name"],
                        item["evidence_type"],
                        content_json,
                        str(item.get("timestamp") or created_at),
                    ),
                )
        return case_id

    def get_evidence_for_case(self, case_id: str) -> list[dict[str, Any]]:
        """Return all evidence records for a case with parsed JSON content."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT evidence_id, case_id, source_name, evidence_type, content, timestamp
                FROM evidence_records
                WHERE case_id = ?
                ORDER BY timestamp ASC, evidence_id ASC
                """,
                (case_id,),
            ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["content"] = json.loads(item["content"])
            results.append(item)
        return results

    def get_sources(self) -> dict[str, dict[str, Any]]:
        """Return source reliability priors keyed by source_name."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM sources ORDER BY source_name ASC"
            ).fetchall()
        return {row["source_name"]: dict(row) for row in rows}

    def update_source_beta(
        self, source_name: str, alpha: float, beta: float, reason: str
    ) -> None:
        """Update a source's Beta(alpha, beta) parameters and log history."""
        total = alpha + beta
        reliability = round(alpha / total, 6) if total > 0 else 0.5
        now = _utc_now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE sources
                SET alpha = ?, beta = ?, reliability = ?, updated_at = ?
                WHERE source_name = ?
                """,
                (alpha, beta, reliability, now, source_name),
            )
            if cur.rowcount == 0:
                raise KeyError(f"Unknown source: {source_name}")
            conn.execute(
                """
                INSERT INTO reliability_history (
                    source_name, alpha, beta, reliability, reason, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (source_name, alpha, beta, reliability, reason, now),
            )

    def get_policies(self) -> list[dict[str, Any]]:
        """Return all decision policies with parsed threshold JSON."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM policies ORDER BY policy_id ASC"
            ).fetchall()
        policies: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["threshold"] = json.loads(item.pop("threshold_json"))
            policies.append(item)
        return policies

    def get_required_evidence(
        self, decision_type: str = "loan_application"
    ) -> list[str]:
        """Return required evidence types for a decision type."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT evidence_type
                FROM required_evidence
                WHERE decision_type = ?
                ORDER BY id ASC
                """,
                (decision_type,),
            ).fetchall()
        return [row["evidence_type"] for row in rows]

    def save_decision_trace(self, trace: dict[str, Any]) -> None:
        """Persist or replace a decision trace."""
        trace_json = json.dumps(trace)
        final_conf = float(trace["uncertainty"]["final_confidence"])
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO decisions_history (
                    trace_id, case_id, timestamp, provider_used, decision,
                    final_confidence, predicted_outcome, actual_outcome, trace_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trace["trace_id"],
                    trace["case_id"],
                    trace["timestamp"],
                    trace["provider_used"],
                    trace["decision"],
                    final_conf,
                    trace.get("predicted_outcome"),
                    trace.get("actual_outcome"),
                    trace_json,
                ),
            )

    def get_decision_trace(self, trace_id: str) -> dict[str, Any] | None:
        """Fetch a single decision trace by trace_id."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT trace_json FROM decisions_history WHERE trace_id = ?",
                (trace_id,),
            ).fetchone()
        return json.loads(row["trace_json"]) if row else None

    def get_latest_trace_for_case(self, case_id: str) -> dict[str, Any] | None:
        """Fetch the most recent decision trace for a case."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT trace_json
                FROM decisions_history
                WHERE case_id = ?
                ORDER BY timestamp DESC, rowid DESC
                LIMIT 1
                """,
                (case_id,),
            ).fetchone()
        return json.loads(row["trace_json"]) if row else None

    def update_decision_outcome(
        self,
        trace_id: str,
        actual_outcome: str,
        error_attribution: dict[str, Any] | None,
    ) -> None:
        """Resolve a pending decision with its actual outcome and attribution."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT trace_json FROM decisions_history WHERE trace_id = ?",
                (trace_id,),
            ).fetchone()
            if not row:
                raise KeyError(f"Unknown trace_id: {trace_id}")
            trace = json.loads(row["trace_json"])
            trace["actual_outcome"] = actual_outcome
            trace["error_attribution"] = error_attribution
            conn.execute(
                """
                UPDATE decisions_history
                SET actual_outcome = ?, trace_json = ?
                WHERE trace_id = ?
                """,
                (actual_outcome, json.dumps(trace), trace_id),
            )

    def list_resolved_decisions(self) -> list[dict[str, Any]]:
        """Return all decision traces that have an actual_outcome."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT trace_json
                FROM decisions_history
                WHERE actual_outcome IS NOT NULL
                ORDER BY timestamp DESC, trace_id ASC
                """
            ).fetchall()
        return [json.loads(r["trace_json"]) for r in rows]

    def list_pending_decisions(self) -> list[dict[str, Any]]:
        """Return all decision traces where actual_outcome is NULL."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT trace_json
                FROM decisions_history
                WHERE actual_outcome IS NULL
                ORDER BY timestamp DESC, trace_id ASC
                """
            ).fetchall()
        return [json.loads(r["trace_json"]) for r in rows]

    def get_calibration_bins(self) -> list[dict[str, Any]]:
        """Return all confidence calibration bins ordered by bin_low."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM calibration_bins ORDER BY bin_low ASC"
            ).fetchall()
        return [dict(r) for r in rows]

    def save_calibration_bins(self, bins: list[dict[str, Any]]) -> None:
        """Replace calibration bins with updated statistics."""
        with self._connect() as conn:
            conn.execute("DELETE FROM calibration_bins")
            for b in bins:
                conn.execute(
                    """
                    INSERT INTO calibration_bins (
                        bin_label, bin_low, bin_high, sample_count,
                        avg_confidence, empirical_accuracy, calibration_factor
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        b["bin_label"],
                        float(b["bin_low"]),
                        float(b["bin_high"]),
                        int(b["sample_count"]),
                        float(b["avg_confidence"]),
                        float(b["empirical_accuracy"]),
                        float(b["calibration_factor"]),
                    ),
                )

    def get_reliability_history(self) -> list[dict[str, Any]]:
        """Return chronological source reliability update history."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM reliability_history ORDER BY id ASC"
            ).fetchall()
        return [dict(r) for r in rows]
