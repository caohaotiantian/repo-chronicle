"""SQLite schema v1 — see docs/contracts/schema.md."""

from __future__ import annotations

SCHEMA_VERSION = 1

SCHEMA_SQL = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS index_meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS commits (
  sha TEXT PRIMARY KEY,
  author_name TEXT NOT NULL,
  author_email TEXT NOT NULL DEFAULT '',
  authored_at INTEGER NOT NULL,
  summary TEXT NOT NULL,
  body TEXT NOT NULL DEFAULT '',
  parents_json TEXT NOT NULL DEFAULT '[]',
  is_merge INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS commit_files (
  sha TEXT NOT NULL,
  path TEXT NOT NULL,
  change_type TEXT NOT NULL,
  additions INTEGER NOT NULL DEFAULT 0,
  deletions INTEGER NOT NULL DEFAULT 0,
  old_path TEXT,
  PRIMARY KEY (sha, path)
);

CREATE TABLE IF NOT EXISTS trailers (
  sha TEXT NOT NULL,
  key TEXT NOT NULL,
  value TEXT NOT NULL,
  PRIMARY KEY (sha, key, value)
);

CREATE TABLE IF NOT EXISTS platform_repos (
  platform TEXT NOT NULL,
  owner TEXT NOT NULL,
  name TEXT NOT NULL,
  remote_url TEXT,
  PRIMARY KEY (platform, owner, name)
);

CREATE TABLE IF NOT EXISTS issues (
  id TEXT PRIMARY KEY,
  platform TEXT NOT NULL,
  number INTEGER NOT NULL,
  title TEXT NOT NULL,
  body TEXT NOT NULL DEFAULT '',
  state TEXT NOT NULL,
  labels_json TEXT NOT NULL DEFAULT '[]',
  author_login TEXT,
  created_at INTEGER,
  closed_at INTEGER,
  url TEXT,
  raw_json TEXT
);

CREATE TABLE IF NOT EXISTS pull_requests (
  id TEXT PRIMARY KEY,
  platform TEXT NOT NULL,
  number INTEGER NOT NULL,
  title TEXT NOT NULL,
  body TEXT NOT NULL DEFAULT '',
  state TEXT NOT NULL,
  draft INTEGER NOT NULL DEFAULT 0,
  author_login TEXT,
  base_ref TEXT,
  head_ref TEXT,
  created_at INTEGER,
  merged_at INTEGER,
  url TEXT,
  raw_json TEXT
);

CREATE TABLE IF NOT EXISTS pr_reviews (
  id TEXT PRIMARY KEY,
  pr_id TEXT NOT NULL,
  author_login TEXT,
  state TEXT,
  body TEXT NOT NULL DEFAULT '',
  submitted_at INTEGER
);

CREATE TABLE IF NOT EXISTS pr_commit_links (
  pr_id TEXT NOT NULL,
  sha TEXT NOT NULL,
  PRIMARY KEY (pr_id, sha)
);

CREATE TABLE IF NOT EXISTS epochs (
  id TEXT PRIMARY KEY,
  title TEXT,
  start_at INTEGER NOT NULL,
  end_at INTEGER NOT NULL,
  summary_facts_json TEXT NOT NULL DEFAULT '{}',
  rank INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS events (
  id TEXT PRIMARY KEY,
  epoch_id TEXT,
  title TEXT NOT NULL,
  event_type TEXT NOT NULL,
  primary_sha TEXT,
  shas_json TEXT NOT NULL DEFAULT '[]',
  paths_json TEXT NOT NULL DEFAULT '[]',
  linked_pr_ids_json TEXT NOT NULL DEFAULT '[]',
  importance REAL NOT NULL DEFAULT 0,
  authored_at INTEGER
);

CREATE TABLE IF NOT EXISTS decisions (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  context TEXT NOT NULL DEFAULT '',
  decision TEXT NOT NULL DEFAULT '',
  consequences TEXT NOT NULL DEFAULT '',
  alternatives_json TEXT NOT NULL DEFAULT '[]',
  status TEXT NOT NULL,
  confidence REAL NOT NULL DEFAULT 0,
  source_type TEXT NOT NULL,
  created_at_commit TEXT,
  stale INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS evidence (
  id TEXT PRIMARY KEY,
  decision_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  ref TEXT NOT NULL,
  quote TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS decision_paths (
  decision_id TEXT NOT NULL,
  path TEXT NOT NULL,
  PRIMARY KEY (decision_id, path)
);

CREATE TABLE IF NOT EXISTS narrative_blocks (
  id TEXT PRIMARY KEY,
  slot TEXT NOT NULL,
  ref_id TEXT,
  text TEXT NOT NULL,
  inputs_hash TEXT NOT NULL,
  model TEXT,
  generated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS graph_edges (
  id TEXT PRIMARY KEY,
  src_type TEXT NOT NULL,
  src_id TEXT NOT NULL,
  dst_type TEXT NOT NULL,
  dst_id TEXT NOT NULL,
  rel TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_commits_authored ON commits(authored_at);
CREATE INDEX IF NOT EXISTS idx_commit_files_path ON commit_files(path);
CREATE INDEX IF NOT EXISTS idx_events_time ON events(authored_at);
"""
