#!/usr/bin/env bash
set -euo pipefail
# usage: query_why.sh [repo] [--file path | --q text]
ROOT="${1:-.}"
shift || true
exec repo-chronicle query why --path "$ROOT" --json "$@"
