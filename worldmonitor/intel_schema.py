"""Additive intelligence storage. Evidence deliberately has no retention cascade."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS intel_stories (
 id TEXT PRIMARY KEY, created REAL NOT NULL, category TEXT NOT NULL,
 region TEXT NOT NULL, country TEXT, seed_title TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS intel_evidence (
 id TEXT PRIMARY KEY, uid TEXT NOT NULL, ingested REAL NOT NULL,
 ts REAL NOT NULL, source TEXT NOT NULL, category TEXT NOT NULL,
 region TEXT NOT NULL, country TEXT, title TEXT NOT NULL, url TEXT,
 publisher TEXT NOT NULL, fingerprint TEXT NOT NULL, metadata TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS intel_evidence_uid ON intel_evidence(uid, ingested);
CREATE INDEX IF NOT EXISTS intel_evidence_time ON intel_evidence(ts, ingested);
CREATE TABLE IF NOT EXISTS intel_retained_text (
 evidence_id TEXT PRIMARY KEY, title TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS intel_presence (
 source TEXT NOT NULL, uid TEXT NOT NULL, checked REAL NOT NULL,
 present INTEGER NOT NULL, PRIMARY KEY(source,uid,checked)
);
CREATE TABLE IF NOT EXISTS intel_membership (
 evidence_id TEXT NOT NULL, story_id TEXT NOT NULL,
 since REAL NOT NULL, until REAL
);
CREATE UNIQUE INDEX IF NOT EXISTS intel_membership_current
 ON intel_membership(evidence_id) WHERE until IS NULL;
CREATE INDEX IF NOT EXISTS intel_membership_story ON intel_membership(story_id, until);
CREATE INDEX IF NOT EXISTS intel_membership_history ON intel_membership(evidence_id, since);
CREATE TABLE IF NOT EXISTS intel_edits (
 id TEXT PRIMARY KEY, created REAL NOT NULL, operation TEXT NOT NULL,
 before_json TEXT NOT NULL, after_json TEXT NOT NULL, undone REAL
);
CREATE TABLE IF NOT EXISTS intel_assessments (
 id TEXT PRIMARY KEY, story_id TEXT NOT NULL, location TEXT NOT NULL,
 rule TEXT NOT NULL, version INTEGER NOT NULL, created REAL NOT NULL,
 fingerprint TEXT NOT NULL, document TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS intel_assessments_story ON intel_assessments(story_id, created);
CREATE TABLE IF NOT EXISTS intel_watches (
 id TEXT PRIMARY KEY, story_id TEXT NOT NULL, location TEXT NOT NULL,
 created REAL NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
 last_fingerprint TEXT, last_state TEXT NOT NULL DEFAULT 'pending'
);
CREATE UNIQUE INDEX IF NOT EXISTS intel_watch_unique ON intel_watches(story_id, location);
CREATE TABLE IF NOT EXISTS intel_updates (
 id INTEGER PRIMARY KEY AUTOINCREMENT, watch_id TEXT NOT NULL,
 created REAL NOT NULL, state TEXT NOT NULL, document TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS collection_runs (
 id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, attempted REAL NOT NULL,
 ok INTEGER NOT NULL, fetched INTEGER NOT NULL, new_rows INTEGER NOT NULL,
 latest_ts REAL, error TEXT
);
CREATE INDEX IF NOT EXISTS collection_runs_source ON collection_runs(source, attempted);
CREATE TABLE IF NOT EXISTS intel_state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
-- How many indexed titles each token appears in. Grouping needs to know which
-- shared words discriminate: a templated corpus ("magnitude", "km", "forest")
-- would otherwise merge distinct events on their boilerplate alone. The running
-- document total lives in intel_state under 'intel_token_documents'.
CREATE TABLE IF NOT EXISTS intel_token_df (
 token TEXT PRIMARY KEY, docs INTEGER NOT NULL
);
"""
