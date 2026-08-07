# CLI JSON 契约（Agent 稳定面）

**版本：** `cli_json_version = 1`  
**规则：**

1. 机器模式（`--json` 或 stdout 非 TTY）下，stdout **恰好一个** JSON 值（object）；日志走 stderr。
2. 成功：进程退出码 `0`；失败：非 `0`，stdout 仍为 JSON error envelope（若可能）。
3. 人类可读：`--text`；未指定时 TTY 可用 text，非 TTY 默认 JSON。
4. 字段只增不删（同 major `cli_json_version`）；破坏性变更升 major。

## 公共 envelope

成功：

```json
{
  "ok": true,
  "cli_json_version": 1,
  "command": "query.overview",
  "data": {}
}
```

失败：

```json
{
  "ok": false,
  "cli_json_version": 1,
  "command": "query.overview",
  "error": {
    "code": "not_initialized|invalid_args|git_error|platform_error|llm_error|internal",
    "message": "human readable",
    "details": {}
  }
}
```

## 命令 → data 形状

### `query overview`

```json
{
  "repo_path": "/abs/path",
  "head": "sha",
  "indexed_at": "ISO-8601",
  "schema_version": 1,
  "metrics": {
    "total_commits": 0,
    "total_authors": 0,
    "date_range": ["ISO", "ISO"],
    "total_files_touched": 0
  },
  "epochs": [
    {
      "id": "epoch-0",
      "title": "string|null",
      "start": "ISO",
      "end": "ISO",
      "commit_count": 0,
      "event_ids": []
    }
  ],
  "top_decisions": [
    { "id": "dec-…", "title": "…", "status": "verified|fuzzy|inferred|imported", "confidence": 0.0 }
  ],
  "platforms": {
    "github": { "enabled": true, "synced": false, "pr_count": 0, "issue_count": 0 },
    "gitcode": { "enabled": true, "synced": false, "pr_count": 0, "issue_count": 0 }
  },
  "narrative": {
    "enabled": true,
    "blocks_count": 0,
    "stale": false
  }
}
```

P0 最小集：`metrics` + `head` + `indexed_at`；`epochs`/`top_decisions` 在分析未跑时为 `[]`。

### `query timeline`

```json
{
  "events": [
    {
      "id": "evt-…",
      "epoch_id": "epoch-0",
      "title": "…",
      "event_type": "milestone|refactor|feature|infra|docs|release|other",
      "primary_sha": "…",
      "authored_at": "ISO",
      "paths": [],
      "linked_pr_ids": [],
      "importance": 0.0
    }
  ],
  "total": 0
}
```

### `query why`

输入：`--path` 与/或 `--q`。

```json
{
  "query": { "path": "src/…", "q": "…" },
  "decisions": [
    {
      "id": "dec-…",
      "title": "…",
      "context": "…",
      "decision": "…",
      "consequences": "…",
      "alternatives_rejected": [],
      "status": "verified|fuzzy|inferred|imported",
      "confidence": 0.0,
      "source_type": "trailer|adr|commit_msg|pr|inline|llm",
      "paths": [],
      "evidence": [
        { "kind": "commit|path|pr|adr|quote", "ref": "…", "quote": "…" }
      ]
    }
  ],
  "total": 0
}
```

### `query history --path`

```json
{
  "path": "src/foo.py",
  "changes": [
    {
      "sha": "…",
      "authored_at": "ISO",
      "author": "…",
      "summary": "…",
      "change_type": "A|M|D|R",
      "additions": 0,
      "deletions": 0
    }
  ],
  "total": 0
}
```

### `query search --q` (alias `--query`)

> Note: do **not** use `--text` for keywords — it conflicts with human/plain mode flags on other commands. Use `--q` / `--query`.

```json
{
  "text": "…",
  "hits": [
    { "kind": "commit|decision|event|pr|issue", "id": "…", "title": "…", "score": 0.0, "snippet": "…" }
  ],
  "total": 0
}
```

### `query impact --file PATH [--depth N]`

Co-change blast radius (undirected BFS on `commit_files` co-change graph; not AST call graph).

```json
{
  "seed": "src/foo",
  "matched": "src/foo/bar.py",
  "depth": 2,
  "direction": "both",
  "blast_radius": 12,
  "nodes": [
    {
      "id": "…",
      "path": "…",
      "hop": 0,
      "impact_score": 1.0,
      "degree": 0,
      "layer": "service",
      "is_seed": true
    }
  ],
  "edges": [{ "source": "…", "target": "…", "weight": 1 }],
  "communities": [{ "id": "comm-0", "label": "src/foo", "size": 4, "members": [] }],
  "related_events": [{ "id": "evt-…", "title": "…", "importance": 0.0 }],
  "graph_stats": { "nodes": 0, "edges": 0, "commit_sample": 0 }
}
```

### `query tour [--max-steps N]`

Rule-based evolution guided tour (epochs + high-importance events).

```json
{
  "source": "rule_epochs_events",
  "step_count": 0,
  "steps": [
    {
      "order": 1,
      "kind": "overview|epoch|event",
      "title": "…",
      "description": "…",
      "event_ids": [],
      "path_hints": [],
      "epoch_id": null
    }
  ]
}
```

### `query cochange [--max-nodes N]`

Global co-change graph with layer tags and communities.

```json
{
  "nodes": [{ "id": "…", "path": "…", "degree": 0, "layer": "api", "color": "#…" }],
  "edges": [{ "source": "…", "target": "…", "weight": 1 }],
  "communities": [],
  "layers": [{ "id": "api", "name": "…", "color": "#…" }],
  "commit_sample": 0
}
```

### `init` / `update` / `rebuild`

```json
{
  "action": "init|update|rebuild",
  "commits_indexed": 0,
  "prs_indexed": 0,
  "issues_indexed": 0,
  "head": "sha",
  "duration_ms": 0,
  "warnings": []
}
```

### `export report --out DIR`

```json
{
  "out_dir": "…",
  "bundle": "chronicle.bundle.json",
  "files_written": []
}
```

### `commit --assist`（默认 dry-run）

```json
{
  "dry_run": true,
  "message": "完整 commit message 文本",
  "trailers": { "Constraint": [], "Rejected": [], "Directive": [] }
}
```

写入需显式 `--write`（或 `--no-dry-run`）。
