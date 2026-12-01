CREATE TABLE IF NOT EXISTS coverages (
    resource_id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES identity_owner(owner_id),
    patient_id TEXT NOT NULL REFERENCES patients(resource_id),
    created_at TEXT NOT NULL,
    payload BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_coverages_owner_time
    ON coverages(owner_id, created_at);
