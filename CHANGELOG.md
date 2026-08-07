# Changelog

All notable changes to **repo-chronicle** are documented here.

## [0.1.0] — 2026-08-07

### Added

- Local Git extract/index (SQLite) with incremental update and history-rewrite rebuild
- GitHub + GitCode platform providers (Canonical PR/Issue model; token optional)
- Analysis: epochs, events, decisions (ADR / Lore trailers / PR / commit / inline)
- Dual-channel narrative: fixed template slots + default LLM with rule-based fallback
- Export: `chronicle.bundle.json`, animation frames (`manifest.json` + `frames.ndjson`)
- Interactive report UI (Vite + GSAP): timeline, decisions, graph, detail drawer, Gource-style animation
- Agent Skill (`skills/repo-chronicle`) + CLI JSON contract for agent integration
- `repo-chronicle commit --assist` Lore trailers (dry-run default; `--write` to commit)
- Large-repo scale planning (`git.auto_sample_threshold`, `max_commits`)
- Scripts: `gates.sh`, `bench_index.py`, `check_licenses.py`, `validate_skill.py`

### Validation

- Real sample: [openJiuwen-ai/jiuwenswarm](https://github.com/openJiuwen-ai/jiuwenswarm) (~200 commits shallow clone)

### License

- Apache License 2.0
