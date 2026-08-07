#!/usr/bin/env bash
set -euo pipefail
ROOT="${1:-.}"
exec repo-chronicle query overview --path "$ROOT" --json
