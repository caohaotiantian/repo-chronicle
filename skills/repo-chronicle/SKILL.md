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

## Core tools (CLI)

```bash
repo-chronicle init --path . --json
repo-chronicle update --path . --json
repo-chronicle query overview --path . --json
repo-chronicle query timeline --path . --json
repo-chronicle query why --path . --file src/foo --json
repo-chronicle query why --path . --q "auth" --json
repo-chronicle query history --path . --file src/foo --json
repo-chronicle query search --path . --text "migrate" --json
repo-chronicle export --path . --out ./report-data --json
repo-chronicle serve --path . --port 8787
```

## Rules

- Do not invent decisions not returned by the tool
- Distinguish `status` = verified | fuzzy | inferred | imported in answers
- Always cite evidence SHAs / PR ids from tool output
- If index is stale vs HEAD, run `repo-chronicle update` first
- Facts and narrative are separate: never present narrative as verified fact

## Integration

Any agent that can run shell commands can integrate these tools. See
[references/INTEGRATION.md](references/INTEGRATION.md).
