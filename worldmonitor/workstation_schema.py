"""Additive workstation migration; evidence and derivations are append-only."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS ws_migrations(version INTEGER PRIMARY KEY, applied REAL NOT NULL);
CREATE TABLE IF NOT EXISTS ws_records(
 id TEXT PRIMARY KEY, logical_id TEXT NOT NULL, kind TEXT NOT NULL,
 case_id TEXT, created REAL NOT NULL, event_time REAL, document TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ws_records_kind ON ws_records(kind,created DESC);
CREATE INDEX IF NOT EXISTS ws_records_case ON ws_records(case_id,created DESC);
CREATE INDEX IF NOT EXISTS ws_records_versions ON ws_records(logical_id,created DESC);
CREATE INDEX IF NOT EXISTS ws_record_keys ON ws_records(kind,json_extract(document,'$.key'));
CREATE TABLE IF NOT EXISTS ws_dependencies(
 parent TEXT NOT NULL, child TEXT NOT NULL, created REAL NOT NULL,
 PRIMARY KEY(parent,child)
);
CREATE INDEX IF NOT EXISTS ws_dependencies_child ON ws_dependencies(child);
CREATE TABLE IF NOT EXISTS ws_documents(
 evidence_id TEXT PRIMARY KEY, content_hash TEXT NOT NULL, scope TEXT NOT NULL,
 path TEXT, bytes INTEGER NOT NULL, archived REAL NOT NULL, licence TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ws_archive_events(
 evidence_id TEXT NOT NULL, created REAL NOT NULL, action TEXT NOT NULL,
 PRIMARY KEY(evidence_id,created)
);
CREATE TABLE IF NOT EXISTS ws_worker_runs(
 id INTEGER PRIMARY KEY, started REAL NOT NULL, finished REAL, error TEXT
);
CREATE VIRTUAL TABLE IF NOT EXISTS ws_fts USING fts5(evidence_id UNINDEXED,text,tokenize='unicode61');
CREATE TRIGGER IF NOT EXISTS ws_evidence_search AFTER INSERT ON intel_evidence BEGIN
 INSERT INTO ws_fts(evidence_id,text) VALUES(new.id,new.title);
END;
CREATE TRIGGER IF NOT EXISTS ws_retained_search AFTER INSERT ON intel_retained_text BEGIN
 DELETE FROM ws_fts WHERE evidence_id=new.evidence_id;
 INSERT INTO ws_fts(evidence_id,text) VALUES(new.evidence_id,new.title);
END;
CREATE TRIGGER IF NOT EXISTS ws_retained_expiry AFTER DELETE ON intel_retained_text BEGIN
 DELETE FROM ws_fts WHERE evidence_id=old.evidence_id;
 INSERT INTO ws_fts(evidence_id,text) SELECT id,title FROM intel_evidence WHERE id=old.evidence_id;
END;
CREATE INDEX IF NOT EXISTS ws_evidence_filter ON intel_evidence(category,region,ingested DESC);
CREATE INDEX IF NOT EXISTS ws_evidence_arrival ON intel_evidence(ingested DESC);
CREATE INDEX IF NOT EXISTS ws_member_evidence ON intel_membership(evidence_id,since,until);
CREATE TRIGGER IF NOT EXISTS ws_records_immutable BEFORE UPDATE ON ws_records BEGIN
 SELECT RAISE(ABORT,'Workstation records are immutable; append a version');
END;
CREATE TRIGGER IF NOT EXISTS ws_records_no_delete BEFORE DELETE ON ws_records BEGIN
 SELECT RAISE(ABORT,'Workstation history is retained');
END;
"""


def migrate(c):
    import time
    c.executescript(SCHEMA)
    c.execute('BEGIN IMMEDIATE')
    if not c.execute('SELECT 1 FROM ws_migrations WHERE version=1').fetchone():
        c.execute('''INSERT INTO ws_fts(evidence_id,text)
          SELECT e.id,COALESCE(NULLIF(e.title,''),t.title,'') FROM intel_evidence e
          LEFT JOIN intel_retained_text t ON t.evidence_id=e.id''')
        c.execute('INSERT INTO ws_migrations VALUES(1,?)', (time.time(),))
    columns = {r[1] for r in c.execute('PRAGMA table_info(events)')}
    for name in ('actor1_code','actor2_code'):
        if name not in columns:
            c.execute(f'ALTER TABLE events ADD COLUMN {name} TEXT')
    c.execute('CREATE INDEX IF NOT EXISTS ws_dyads ON events(actor1_code,actor2_code,ts,ingested)')
