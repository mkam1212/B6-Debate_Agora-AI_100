"""Additive anonymous website counters; no account identifiers or raw URLs."""
SCHEMA = """
CREATE TABLE site_traffic_meta (
 id INTEGER PRIMARY KEY CHECK(id=1), started_at INTEGER NOT NULL
);
INSERT INTO site_traffic_meta VALUES (1,CAST(strftime('%s','now') AS INTEGER));
CREATE TABLE site_visitors (
 id TEXT PRIMARY KEY, first_seen INTEGER NOT NULL, last_seen INTEGER NOT NULL,
 last_source TEXT NOT NULL CHECK(last_source IN ('other','qr')),
 seen_other INTEGER NOT NULL DEFAULT 0, seen_qr INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE site_visit_days (
 day TEXT NOT NULL, visitor_id TEXT NOT NULL REFERENCES site_visitors(id),
 source TEXT NOT NULL CHECK(source IN ('other','qr')), views INTEGER NOT NULL DEFAULT 1,
 PRIMARY KEY(day,visitor_id,source)
);
"""
