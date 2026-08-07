#!/usr/bin/env bash
# Full product gates for P8 / CI.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "== pytest =="
uv run pytest -q

echo "== skill =="
uv run python scripts/validate_skill.py

echo "== licenses =="
uv run python scripts/check_licenses.py

echo "== report =="
if [[ -d report/node_modules ]]; then
  # Prefer npm scripts to avoid pnpm's pre-run install / approve-builds friction in CI
  (cd report && npm test && npm run build)
elif command -v pnpm >/dev/null 2>&1; then
  (cd report && pnpm install --ignore-scripts && pnpm test && pnpm build) || \
    (cd report && npm install --legacy-peer-deps && npm test && npm run build)
else
  echo "skip report: run: cd report && npm install && npm test && npm run build"
fi

echo "== cli help =="
uv run repo-chronicle --help >/dev/null
uv run repo-chronicle query --help >/dev/null

echo "ALL GATES GREEN"
