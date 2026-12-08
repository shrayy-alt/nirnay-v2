"""SQLite repository for Nirnay."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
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

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def _insert_case_and_evidence(
        conn: sqlite3.Connection,
        applicant: dict[str, Any],
        evidence_items: list[dict[str, Any]],
    ) -> str:
        case_id = str(
            applicant.get("case_id") or f"CASE-CUSTOM-{uuid4().hex[:8].upper()}"
        )
        created_at = str(applicant.get("created_at") or _utc_now_iso())

        conn.execute(
            """
            INSERT INTO applicants (
                case_id, applicant_name, requested_amount, currency,
                purpose, seeded_outcome, is_demo, domain, job_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                case_id,
                applicant["applicant_name"],
                float(applicant["requested_amount"]),
                str(applicant.get("currency") or "INR"),
                str(applicant.get("purpose") or "Personal Loan"),
                applicant.get("seeded_outcome"),
                int(applicant.get("is_demo", 0)),
                str(applicant.get("domain") or "loans"),
                applicant.get("job_id"),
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

    @staticmethod
    def _upsert_trace(conn: sqlite3.Connection, trace: dict[str, Any]) -> None:
        trace_json = json.dumps(trace)
        final_conf = float(trace["uncertainty"]["final_confidence"])
        domain = str(trace.get("domain") or "loans")
        conn.execute(
            """
            INSERT OR REPLACE INTO decisions_history (
                trace_id, case_id, timestamp, provider_used, decision,
                final_confidence, predicted_outcome, actual_outcome, domain, trace_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                domain,
                trace_json,
            ),
        )

    def init_schema(self) -> None:
        """Create database tables if they do not exist and apply additive migrations."""
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        additive_columns: tuple[tuple[str, str, str], ...] = (
            ("applicants", "domain", "TEXT NOT NULL DEFAULT 'loans'"),
            ("applicants", "job_id", "TEXT"),
            ("sources", "domain", "TEXT NOT NULL DEFAULT 'loans'"),
            ("policies", "domain", "TEXT NOT NULL DEFAULT 'loans'"),
            ("decisions_history", "domain", "TEXT NOT NULL DEFAULT 'loans'"),
            ("reliability_history", "domain", "TEXT NOT NULL DEFAULT 'loans'"),
        )
        with self._connect() as conn:
            conn.executescript(schema_sql)
            for table, column, col_def in additive_columns:
                existing = {
                    row["name"]
                    for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
                }
                if column not in existing:
                    conn.execute(
                        f"ALTER TABLE {table} ADD COLUMN {column} {col_def}"
                    )

    def seed_reference_data(
        self,
        sources: list[tuple[str, str, float, float]],
        policies: list[tuple[str, str, str, str, str, str]],
        required_evidence: list[tuple[str, str]],
        init_ts: str,
        reliability_snapshots: list[tuple[str, float, float, str, str]] | None = None,
        domain: str = "loans",
    ) -> None:
        """Insert initial sources, policies, required evidence, and reliability history in one transaction."""
        with self._connect() as conn:
            for source_name, display_name, alpha, beta in sources:
                reliability = round(alpha / (alpha + beta), 6) if (alpha + beta) > 0 else 0.5
                conn.execute(
                    """
                    INSERT INTO sources (source_name, display_name, alpha, beta, reliability, domain, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (source_name, display_name, alpha, beta, reliability, domain, init_ts),
                )
                conn.execute(
                    """
                    INSERT INTO reliability_history (
                        source_name, alpha, beta, reliability, reason, domain, recorded_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (source_name, alpha, beta, reliability, "Initial Beta prior", domain, init_ts),
                )

            conn.executemany(
                """
                INSERT INTO policies (policy_id, name, rule_type, threshold_json, action, description, domain)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [(*policy, domain) for policy in policies],
            )

            conn.executemany(
                """
                INSERT INTO required_evidence (decision_type, evidence_type)
                VALUES (?, ?)
                """,
                required_evidence,
            )

            if reliability_snapshots:
                for src, alpha, beta, reason, recorded_at in reliability_snapshots:
                    rel = round(alpha / (alpha + beta), 6) if (alpha + beta) > 0 else 0.5
                    conn.execute(
                        """
                        INSERT INTO reliability_history (
                            source_name, alpha, beta, reliability, reason, domain, recorded_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (src, alpha, beta, rel, reason, domain, recorded_at),
                    )

    def bulk_create_cases_and_traces(
        self,
        cases_with_evidence: list[tuple[dict[str, Any], list[dict[str, Any]]]],
        traces: list[dict[str, Any]],
    ) -> None:
        """Persist multiple applicants, evidence records, and decision traces in a single transaction."""
        with self._connect() as conn:
            for applicant, evidence_items in cases_with_evidence:
                self._insert_case_and_evidence(conn, applicant, evidence_items)
            for trace in traces:
                self._upsert_trace(conn, trace)

    def get_case(self, case_id: str) -> dict[str, Any] | None:
        """Fetch a single applicant case by ID."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM applicants WHERE case_id = ?",
                (case_id,),
            ).fetchone()
        return dict(row) if row else None

    def list_cases(self, domain: str | None = "loans") -> list[dict[str, Any]]:
        """List applicant cases filtered by domain (or all when domain is None)."""
        with self._connect() as conn:
            if domain is None:
                rows = conn.execute(
                    "SELECT * FROM applicants ORDER BY is_demo DESC, case_id ASC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM applicants WHERE domain = ? ORDER BY is_demo DESC, case_id ASC",
                    (domain,),
                ).fetchall()
        return [dict(r) for r in rows]

    def create_custom_case(
        self, applicant: dict[str, Any], evidence_items: list[dict[str, Any]]
    ) -> str:
        """Persist a new custom applicant and associated evidence items."""
        with self._connect() as conn:
            return self._insert_case_and_evidence(conn, applicant, evidence_items)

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

    def get_sources(self, domain: str | None = "loans") -> dict[str, dict[str, Any]]:
        """Return source reliability priors keyed by source_name."""
        with self._connect() as conn:
            if domain is None:
                rows = conn.execute(
                    "SELECT * FROM sources ORDER BY source_name ASC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM sources WHERE domain = ? ORDER BY source_name ASC",
                    (domain,),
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
            src_row = conn.execute(
                "SELECT domain FROM sources WHERE source_name = ?",
                (source_name,),
            ).fetchone()
            src_domain = str(src_row["domain"]) if src_row else "loans"
            conn.execute(
                """
                INSERT INTO reliability_history (
                    source_name, alpha, beta, reliability, reason, domain, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (source_name, alpha, beta, reliability, reason, src_domain, now),
            )

    def get_policies(self, domain: str | None = "loans") -> list[dict[str, Any]]:
        """Return decision policies with parsed threshold JSON."""
        with self._connect() as conn:
            if domain is None:
                rows = conn.execute(
                    "SELECT * FROM policies ORDER BY policy_id ASC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM policies WHERE domain = ? ORDER BY policy_id ASC",
                    (domain,),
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
        with self._connect() as conn:
            self._upsert_trace(conn, trace)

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

    def list_resolved_decisions(
        self, domain: str | None = "loans"
    ) -> list[dict[str, Any]]:
        """Return decision traces that have an actual_outcome."""
        with self._connect() as conn:
            if domain is None:
                rows = conn.execute(
                    """
                    SELECT trace_json
                    FROM decisions_history
                    WHERE actual_outcome IS NOT NULL
                    ORDER BY timestamp DESC, trace_id ASC
                    """
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT trace_json
                    FROM decisions_history
                    WHERE actual_outcome IS NOT NULL AND domain = ?
                    ORDER BY timestamp DESC, trace_id ASC
                    """,
                    (domain,),
                ).fetchall()
        return [json.loads(r["trace_json"]) for r in rows]

    def list_pending_decisions(
        self, domain: str | None = "loans"
    ) -> list[dict[str, Any]]:
        """Return decision traces where actual_outcome is NULL."""
        with self._connect() as conn:
            if domain is None:
                rows = conn.execute(
                    """
                    SELECT trace_json
                    FROM decisions_history
                    WHERE actual_outcome IS NULL
                    ORDER BY timestamp DESC, trace_id ASC
                    """
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT trace_json
                    FROM decisions_history
                    WHERE actual_outcome IS NULL AND domain = ?
                    ORDER BY timestamp DESC, trace_id ASC
                    """,
                    (domain,),
                ).fetchall()
        return [json.loads(r["trace_json"]) for r in rows]

    def get_calibration_bins(self, domain: str = "loans") -> list[dict[str, Any]]:
        """Return confidence calibration bins ordered by bin_low."""
        with self._connect() as conn:
            if domain == "loans":
                rows = conn.execute(
                    "SELECT * FROM calibration_bins ORDER BY bin_low ASC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM domain_calibration_bins WHERE domain = ? ORDER BY bin_low ASC",
                    (domain,),
                ).fetchall()
        return [dict(r) for r in rows]

    def save_calibration_bins(
        self, bins: list[dict[str, Any]], domain: str = "loans"
    ) -> None:
        """Replace calibration bins with updated statistics."""
        with self._connect() as conn:
            if domain == "loans":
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
            else:
                conn.execute(
                    "DELETE FROM domain_calibration_bins WHERE domain = ?",
                    (domain,),
                )
                for b in bins:
                    conn.execute(
                        """
                        INSERT INTO domain_calibration_bins (
                            domain, bin_label, bin_low, bin_high, sample_count,
                            avg_confidence, empirical_accuracy, calibration_factor
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            domain,
                            b["bin_label"],
                            float(b["bin_low"]),
                            float(b["bin_high"]),
                            int(b["sample_count"]),
                            float(b["avg_confidence"]),
                            float(b["empirical_accuracy"]),
                            float(b["calibration_factor"]),
                        ),
                    )

    def get_reliability_history(
        self, domain: str | None = "loans"
    ) -> list[dict[str, Any]]:
        """Return chronological source reliability update history."""
        with self._connect() as conn:
            if domain is None:
                rows = conn.execute(
                    "SELECT * FROM reliability_history ORDER BY id ASC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM reliability_history WHERE domain = ? ORDER BY id ASC",
                    (domain,),
                ).fetchall()
        return [dict(r) for r in rows]

    def save_job(self, job: dict[str, Any]) -> str:
        """Persist or replace a recruitment job requisition."""
        job_id = str(job.get("job_id") or f"JOB-{uuid4().hex[:8].upper()}")
        must_haves_json = (
            job["must_haves_json"]
            if isinstance(job.get("must_haves_json"), str)
            else json.dumps(job.get("must_haves") or [])
        )
        rubric_json = (
            job["rubric_json"]
            if isinstance(job.get("rubric_json"), str)
            else json.dumps(job.get("rubric") or {})
        )
        created_at = str(job.get("created_at") or _utc_now_iso())
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO jobs (
                    job_id, title, department, must_haves_json, rubric_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    str(job["title"]),
                    str(job["department"]),
                    must_haves_json,
                    rubric_json,
                    created_at,
                ),
            )
        return job_id

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        """Fetch a single job requisition by job_id."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
        if not row:
            return None
        item = dict(row)
        item["must_haves"] = json.loads(item.pop("must_haves_json"))
        item["rubric"] = json.loads(item.pop("rubric_json"))
        return item

    def list_jobs(self) -> list[dict[str, Any]]:
        """List all job requisitions."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC, job_id ASC"
            ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["must_haves"] = json.loads(item.pop("must_haves_json"))
            item["rubric"] = json.loads(item.pop("rubric_json"))
            results.append(item)
        return results

    def get_llm_cache(self, cache_key: str) -> dict[str, Any] | None:
        """Fetch a cached LLM response by cache_key."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM llm_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
        if not row:
            return None
        item = dict(row)
        item["response"] = json.loads(item.pop("response_json"))
        return item

    def save_llm_cache(
        self,
        cache_key: str,
        response: dict[str, Any] | str,
        provider_used: str,
        model_used: str,
        rubric_version: str = "v1",
    ) -> None:
        """Persist or replace a cached LLM response."""
        response_json = (
            response if isinstance(response, str) else json.dumps(response)
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO llm_cache (
                    cache_key, response_json, provider_used, model_used, rubric_version, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    cache_key,
                    response_json,
                    provider_used,
                    model_used,
                    rubric_version,
                    _utc_now_iso(),
                ),
            )

    def add_human_review(self, review: dict[str, Any]) -> str:
        """Append an immutable human review event."""
        review_id = str(review.get("review_id") or f"REV-{uuid4().hex[:10].upper()}")
        timestamp = str(review.get("timestamp") or _utc_now_iso())
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO human_reviews (
                    review_id, trace_id, case_id, status, reviewer, action, reason, timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    review_id,
                    str(review["trace_id"]),
                    str(review["case_id"]),
                    str(review["status"]),
                    str(review["reviewer"]),
                    str(review["action"]),
                    str(review["reason"]),
                    timestamp,
                ),
            )
        return review_id

    def get_human_reviews(
        self, *, trace_id: str | None = None, case_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Return chronological human review events filtered by trace_id or case_id."""
        clauses: list[str] = []
        params: list[Any] = []
        if trace_id is not None:
            clauses.append("trace_id = ?")
            params.append(trace_id)
        if case_id is not None:
            clauses.append("case_id = ?")
            params.append(case_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM human_reviews {where} ORDER BY timestamp ASC, rowid ASC",
                params,
            ).fetchall()
        return [dict(r) for r in rows]
