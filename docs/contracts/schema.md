# 存储与配置契约

## 运行时目录

默认：`<repo>/.repo-chronicle/`

```
.repo-chronicle/
  index.db
  config.toml          # 可选：从项目根 .repo-chronicle.toml 复制/合并
  cache/
    narrative/
  export/              # 最近一次 export 可选缓存
```

`schema_version` 存在 `index_meta`；不匹配时 CLI 提示 `rebuild`（或自动 rebuild，配置控制）。

## SQLite schema_version = 1

```sql
PRAGMA journal_mode=WAL;

CREATE TABLE index_meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE commits (
  sha TEXT PRIMARY KEY,
  author_name TEXT NOT NULL,
  author_email TEXT NOT NULL DEFAULT '',
  authored_at INTEGER NOT NULL,  -- unix seconds UTC
  summary TEXT NOT NULL,
  body TEXT NOT NULL DEFAULT '',
  parents_json TEXT NOT NULL DEFAULT '[]',
  is_merge INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE commit_files (
  sha TEXT NOT NULL,
  path TEXT NOT NULL,
  change_type TEXT NOT NULL,  -- A M D R
  additions INTEGER NOT NULL DEFAULT 0,
  deletions INTEGER NOT NULL DEFAULT 0,
  old_path TEXT,
  PRIMARY KEY (sha, path)
);

CREATE TABLE trailers (
  sha TEXT NOT NULL,
  key TEXT NOT NULL,
  value TEXT NOT NULL,
  PRIMARY KEY (sha, key, value)
);

CREATE TABLE platform_repos (
  platform TEXT NOT NULL,  -- github|gitcode
  owner TEXT NOT NULL,
  name TEXT NOT NULL,
  remote_url TEXT,
  PRIMARY KEY (platform, owner, name)
);

CREATE TABLE issues (
  id TEXT PRIMARY KEY,  -- platform:number or platform:node_id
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

CREATE TABLE pull_requests (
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

CREATE TABLE pr_reviews (
  id TEXT PRIMARY KEY,
  pr_id TEXT NOT NULL,
  author_login TEXT,
  state TEXT,
  body TEXT NOT NULL DEFAULT '',
  submitted_at INTEGER
);

CREATE TABLE pr_commit_links (
  pr_id TEXT NOT NULL,
  sha TEXT NOT NULL,
  PRIMARY KEY (pr_id, sha)
);

CREATE TABLE epochs (
  id TEXT PRIMARY KEY,
  title TEXT,
  start_at INTEGER NOT NULL,
  end_at INTEGER NOT NULL,
  summary_facts_json TEXT NOT NULL DEFAULT '{}',
  rank INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE events (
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

CREATE TABLE decisions (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  context TEXT NOT NULL DEFAULT '',
  decision TEXT NOT NULL DEFAULT '',
  consequences TEXT NOT NULL DEFAULT '',
  alternatives_json TEXT NOT NULL DEFAULT '[]',
  status TEXT NOT NULL,  -- verified|fuzzy|inferred|imported
  confidence REAL NOT NULL DEFAULT 0,
  source_type TEXT NOT NULL,
  created_at_commit TEXT,
  stale INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE evidence (
  id TEXT PRIMARY KEY,
  decision_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  ref TEXT NOT NULL,
  quote TEXT NOT NULL DEFAULT ''
);

CREATE TABLE decision_paths (
  decision_id TEXT NOT NULL,
  path TEXT NOT NULL,
  PRIMARY KEY (decision_id, path)
);

CREATE TABLE narrative_blocks (
  id TEXT PRIMARY KEY,
  slot TEXT NOT NULL,
  ref_id TEXT,
  text TEXT NOT NULL,
  inputs_hash TEXT NOT NULL,
  model TEXT,
  generated_at INTEGER NOT NULL
);

CREATE TABLE graph_edges (
  id TEXT PRIMARY KEY,
  src_type TEXT NOT NULL,
  src_id TEXT NOT NULL,
  dst_type TEXT NOT NULL,
  dst_id TEXT NOT NULL,
  rel TEXT NOT NULL  -- governs|evidence_of|supersedes|linked_pr|co_change
);

CREATE INDEX idx_commits_authored ON commits(authored_at);
CREATE INDEX idx_commit_files_path ON commit_files(path);
CREATE INDEX idx_events_time ON events(authored_at);
```

`index_meta` 关键键：`schema_version`、`head_sha`、`last_full_index_at`、`config_hash`。

## 配置：`.repo-chronicle.toml`

```toml
schema_version = 1

[git]
# first_parent = false
# since = ""  # optional ISO date

[platforms]
enabled = true  # master switch; default on per product decision

[platforms.github]
enabled = true
# token_env = "GITHUB_TOKEN"

[platforms.gitcode]
enabled = true
# token_env = "GITCODE_TOKEN"

[narrative]
enabled = true  # default ON
locale = "zh-CN"
# provider = "openai_compatible"  # or ollama
# base_url = ""
# model = ""
# api_key_env = "REPO_CHRONICLE_LLM_API_KEY"

[analysis]
# epoch_gap_days = 45
# min_event_files = 8

[animation]
# max_paths = 2000
# sample_every_n_commits = 1
# max_keyframes = 5000

[report]
# port = 8787
```

Token **仅**从环境变量读取，不写入仓库配置文件明文。
