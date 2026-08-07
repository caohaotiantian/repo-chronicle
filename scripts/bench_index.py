#!/usr/bin/env python3
"""Benchmark init on a git repo (writes into that repo's .repo-chronicle)."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

# allow running without install
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from repo_chronicle.git.extractor import estimate_commit_count  # noqa: E402
from repo_chronicle.pipeline import init_repo  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("repo", type=Path, help="Path to git repository")
    p.add_argument(
        "--clean",
        action="store_true",
        help="Remove existing .repo-chronicle before timing",
    )
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    repo = args.repo.resolve()
    if args.clean:
        d = repo / ".repo-chronicle"
        if d.exists():
            shutil.rmtree(d)
        cfg = repo / ".repo-chronicle.toml"
        # keep user config if present

    estimate = estimate_commit_count(repo)
    t0 = time.perf_counter()
    result = init_repo(repo)
    elapsed = time.perf_counter() - t0
    payload = {
        "repo": str(repo),
        "commit_estimate": estimate,
        "commits_indexed": result.commits_indexed,
        "duration_s": round(elapsed, 3),
        "duration_ms": result.duration_ms,
        "commits_per_s": round(result.commits_indexed / elapsed, 1) if elapsed else 0,
        "warnings": result.warnings,
        "head": result.head,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"repo={repo.name} estimate={estimate} indexed={result.commits_indexed} "
            f"time={elapsed:.2f}s rate={payload['commits_per_s']}/s"
        )
        if result.warnings:
            print("warnings:", "; ".join(result.warnings[:8]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
