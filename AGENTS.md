# AGENTS.md — repo-chronicle

## Project

**repo-chronicle** builds a code-evolution chronicle from local git (+ optional GitHub/GitCode PR/Issue), with dual-channel **facts** vs **LLM narrative**, interactive GSAP report (including Gource-like animation), and an **Agent Skill** that calls **CLI tools** (no first-class MCP).

License: Apache-2.0. Design: `docs/REQUIREMENTS_AND_DESIGN.md`. Roadmap: `docs/PRODUCT_ROADMAP.md`. Contracts: `docs/contracts/`.

## Anchor map

| Role | Location |
|------|----------|
| _load-bearing-docs_ | `docs/REQUIREMENTS_AND_DESIGN.md`, `docs/contracts/*`, `docs/PRODUCT_ROADMAP.md` |
| _common-commands_ | See below |
| _engineering-norms_ | Dual-channel facts≠narrative; CLI JSON per `docs/contracts/cli-json.md`; Apache-2.0 deps only on required path |
| _testing_ | `tests/p0`… per phase; fixtures under `tests/fixtures` |

## Common commands

```bash
uv sync
uv run pytest -q
uv run pytest tests/p0 -q
uv run repo-chronicle --help
uv run repo-chronicle init --path .
uv run repo-chronicle update
uv run repo-chronicle query overview --json
```

Report frontend (later phases):

```bash
pnpm -C report install
pnpm -C report build
pnpm -C report test
```

## Engineering norms

1. Machine CLI output must match `docs/contracts/cli-json.md`.
2. Never write LLM text into facts tables or `facts` JSON.
3. Platform fetches: skip without token; warn; never require network in default CI tests.
4. Prefer small reversible commits per roadmap phase.
5. Progress: update `docs/PRODUCT_ROADMAP.md` when a phase completes.

## Working state

Task plans live under `.agent/<task>/plan.md` (gitignored). Product roadmap is committed.
