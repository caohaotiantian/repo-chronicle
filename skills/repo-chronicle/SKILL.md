---
name: repo-chronicle
description: >
  Query a project's code evolution chronicle from git history: development eras,
  milestone events, architectural decisions, and background rationale. Use when
  the user or agent needs project history, why a design exists, decision context,
  onboarding narrative, timeline of changes, or path evolution. Triggers include
  "project history", "why was this built", "evolution", "chronicle", "historical
  decisions", "onboarding this repo".
license: Apache-2.0
compatibility: Requires git and the repo-chronicle CLI (uv tool / pip install).
metadata:
  author: repo-chronicle
  version: "0.1"
---

# repo-chronicle

## When to use

- Understanding how the codebase evolved
- Finding historical decisions and rejected alternatives
- Before large refactors (query why on target paths)
- Generating onboarding narratives from real git history

## Prerequisites

1. Repository root with `.git`
2. Index present — if missing run `repo-chronicle init --path <repo>`
3. Prefer `--json` for machine-readable output

## Do you need a separate LLM Key?

**Usually no**, when this skill is used **inside a host agent** (Claude Code / Cursor / Codex / Grok…):

| 能力 | 是否需要独立 LLM Key |
|------|----------------------|
| `query overview/timeline/why/history/search` | **不需要** — 本地 Git/SQLite，宿主 Agent 自己读 JSON 并解释 |
| `init` / `update` 建索引与决策挖掘 | **不需要** — 规则/启发式为主 |
| 报告里的「优美叙事」 | **推荐由宿主 Agent 写** — 用 query 返回的 `facts` 生成，无需再配 Key |
| CLI 离线 `export` 自带 LLM 叙事块 | 需要 `.env`/`OPENAI_*`（可选） |

推荐 Agent 工作流（**无外部 LLM Key**）：

```bash
repo-chronicle init --path . --json          # 可带规则叙事；也可忽略 narrative
repo-chronicle query overview --json
repo-chronicle query why --file <path> --json
# 然后由宿主 Agent 基于 data.facts / decisions / evidence 写给人看的说明
```

若项目根目录有 `.env`（`OPENAI_API_KEY` / `OPENAI_BASE_URL` / `OPENAI_MODEL`），`init`/`export` 会自动用于**可选**的槽位叙事；**已存在的环境变量不会被 .env 覆盖**。

## Core tools (CLI)

```bash
repo-chronicle init --path . --json
repo-chronicle update --path . --json
repo-chronicle query overview --path . --json
repo-chronicle query timeline --path . --json
repo-chronicle query why --path . --file src/foo --json
repo-chronicle query why --path . --q "auth" --json
repo-chronicle query history --path . --file src/foo --json
repo-chronicle query search --path . --q "migrate" --json
repo-chronicle query impact --path . --file src/foo --depth 2 --json
repo-chronicle query tour --path . --json
repo-chronicle query cochange --path . --json
repo-chronicle export --path . --out ./report-data --json
repo-chronicle serve --path . --port 8787
```

| 查询 | 用途 |
|------|------|
| `impact --file` | 共变影响半径（BFS，非 AST 调用图） |
| `tour` | 规则演进导览（epoch + 关键事件） |
| `cochange` | 全局共变图 + 社区 + 架构层标签 |

## Rules

- Do not invent decisions not returned by the tool
- Distinguish `status` = verified | fuzzy | inferred | imported in answers
- Always cite evidence SHAs / PR ids from tool output
- If index is stale vs HEAD, run `repo-chronicle update` first
- Facts and narrative are separate: never present narrative as verified fact
- When answering humans, prefer host-agent prose grounded in tool `facts` + `evidence`
- `impact` is **co-change** blast radius, not import/call-graph dependency

## Integration

Any agent that can run shell commands can integrate these tools. See
[references/INTEGRATION.md](references/INTEGRATION.md).
