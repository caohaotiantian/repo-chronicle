# Integrating repo-chronicle tools (no MCP required)

`repo-chronicle` exposes a **stable CLI JSON contract** (`docs/contracts/cli-json.md`).
Agents and platforms should shell-out to these commands rather than embedding git logic.

## Install

```bash
# from source
uv tool install /path/to/repo_spring_and_autumn_annals
# or
uv pip install -e /path/to/repo_spring_and_autumn_annals
```

## Typical agent workflow

1. `repo-chronicle query overview --json` — map of epochs / metrics  
2. `repo-chronicle query why --file <path> --json` or `--q "<question>"`  
3. `repo-chronicle query timeline --json` for milestones  
4. `repo-chronicle query history --file <path> --json` for file archaeology  

## Envelope

Success:

```json
{ "ok": true, "cli_json_version": 1, "command": "query.overview", "data": {} }
```

Failure: `ok: false` + `error.code` / `error.message`, non-zero exit.

## Optional human report

```bash
repo-chronicle export --out ./report-data
repo-chronicle serve --port 8787
```

Interactive UI includes timeline, decision list, provenance graph, detail drawer, and Gource-style GSAP animation.

## Platforms

- GitHub / GitCode PR·Issue sync runs on init/update when tokens are set  
  (`GITHUB_TOKEN` / `GH_TOKEN`, `GITCODE_TOKEN`)  
- Without tokens, git-only mode still works (warnings in JSON)
