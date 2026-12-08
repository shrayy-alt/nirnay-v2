CREATE TABLE IF NOT EXISTS applicants (
    case_id TEXT PRIMARY KEY,
    applicant_name TEXT NOT NULL,
    requested_amount REAL NOT NULL,
    currency TEXT NOT NULL DEFAULT 'INR',
    purpose TEXT NOT NULL,
    seeded_outcome TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sources (
    source_name TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    alpha REAL NOT NULL,
    beta REAL NOT NULL,
    reliability REAL NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence_records (
    evidence_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    source_name TEXT NOT NULL,
    evidence_type TEXT NOT NULL,
    content TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES applicants(case_id),
    FOREIGN KEY (source_name) REFERENCES sources(source_name)
);

CREATE TABLE IF NOT EXISTS policies (
    policy_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    rule_type TEXT NOT NULL,
    threshold_json TEXT NOT NULL,
    action TEXT NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS required_evidence (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    decision_type TEXT NOT NULL,
    evidence_type TEXT NOT NULL,
    UNIQUE(decision_type, evidence_type)
);

CREATE TABLE IF NOT EXISTS decisions_history (
    trace_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    provider_used TEXT NOT NULL,
    decision TEXT NOT NULL,
    final_confidence REAL NOT NULL,
    predicted_outcome TEXT,
    actual_outcome TEXT,
    trace_json TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES applicants(case_id)
);

CREATE TABLE IF NOT EXISTS calibration_bins (
    bin_label TEXT PRIMARY KEY,
    bin_low REAL NOT NULL,
    bin_high REAL NOT NULL,
    sample_count INTEGER NOT NULL,
    avg_confidence REAL NOT NULL,
    empirical_accuracy REAL NOT NULL,
    calibration_factor REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS reliability_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_name TEXT NOT NULL,
    alpha REAL NOT NULL,
    beta REAL NOT NULL,
    reliability REAL NOT NULL,
    reason TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    FOREIGN KEY (source_name) REFERENCES sources(source_name)
);
