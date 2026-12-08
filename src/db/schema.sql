CREATE TABLE IF NOT EXISTS applicants (
    case_id TEXT PRIMARY KEY,
    applicant_name TEXT NOT NULL,
    requested_amount REAL NOT NULL,
    currency TEXT NOT NULL DEFAULT 'INR',
    purpose TEXT NOT NULL,
    seeded_outcome TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0,
    domain TEXT NOT NULL DEFAULT 'loans',
    job_id TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sources (
    source_name TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    alpha REAL NOT NULL,
    beta REAL NOT NULL,
    reliability REAL NOT NULL,
    domain TEXT NOT NULL DEFAULT 'loans',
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
    description TEXT NOT NULL,
    domain TEXT NOT NULL DEFAULT 'loans'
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
    domain TEXT NOT NULL DEFAULT 'loans',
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
    domain TEXT NOT NULL DEFAULT 'loans',
    recorded_at TEXT NOT NULL,
    FOREIGN KEY (source_name) REFERENCES sources(source_name)
);

CREATE TABLE IF NOT EXISTS domain_calibration_bins (
    domain TEXT NOT NULL,
    bin_label TEXT NOT NULL,
    bin_low REAL NOT NULL,
    bin_high REAL NOT NULL,
    sample_count INTEGER NOT NULL,
    avg_confidence REAL NOT NULL,
    empirical_accuracy REAL NOT NULL,
    calibration_factor REAL NOT NULL,
    PRIMARY KEY (domain, bin_label)
);

CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    department TEXT NOT NULL,
    must_haves_json TEXT NOT NULL,
    rubric_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS llm_cache (
    cache_key TEXT PRIMARY KEY,
    response_json TEXT NOT NULL,
    provider_used TEXT NOT NULL,
    model_used TEXT NOT NULL,
    rubric_version TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS human_reviews (
    review_id TEXT PRIMARY KEY,
    trace_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    status TEXT NOT NULL,
    reviewer TEXT NOT NULL,
    action TEXT NOT NULL,
    reason TEXT NOT NULL,
    timestamp TEXT NOT NULL
);
