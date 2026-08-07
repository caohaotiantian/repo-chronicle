"""Run analysis and persist results."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from repo_chronicle.analyze.decisions import (
    CommitDecisionSrc,
    PrDecisionSrc,
    merge_decisions,
    mine_from_adrs,
    mine_from_commit_bodies,
    mine_from_prs,
    mine_from_trailers,
    mine_inline_from_files,
)
from repo_chronicle.analyze.epochs import CommitLite, segment_epochs
from repo_chronicle.analyze.events import CommitForEvent, detect_events
from repo_chronicle.store.db import Store

ANALYSIS_VERSION = "2"


def _git_tags_with_dates(repo: Path) -> list[tuple[str, int]]:
    """Return (tag_name, commit_authored_at) for tags pointing at commits."""
    try:
        proc = subprocess.run(
            [
                "git",
                "-C",
                str(repo),
                "for-each-ref",
                "--format=%(refname:short)%00%(objecttype)%00%(creatordate:unix)%00%(*objectname)",
                "refs/tags",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError:
        return []
    if proc.returncode != 0:
        return []
    out: list[tuple[str, int]] = []
    for line in proc.stdout.splitlines():
        parts = line.split("\0")
        if len(parts) < 3:
            continue
        name, otype, created = parts[0], parts[1], parts[2]
        try:
            ts = int(created) if created else 0
        except ValueError:
            ts = 0
        if ts:
            out.append((name, ts))
    return out


def run_analysis(repo_path: Path, store: Store, config: dict[str, Any]) -> dict[str, int]:
    """Rebuild epochs/events/decisions/graph edges from current index."""
    analysis_cfg = config.get("analysis", {})
    gap_days = int(analysis_cfg.get("epoch_gap_days", 45))
    min_event_files = int(analysis_cfg.get("min_event_files", 8))

    commits = store.list_commits_full()
    if not commits:
        store.clear_analysis_tables()
        store.set_meta("analysis_version", ANALYSIS_VERSION)
        return {"epochs": 0, "events": 0, "decisions": 0}

    lites = [
        CommitLite(sha=c["sha"], authored_at=c["authored_at"], summary=c["summary"])
        for c in commits
    ]
    tags = _git_tags_with_dates(repo_path)
    tag_ts = [t for _, t in tags]
    tag_by_day = {t: name for name, t in tags}

    epochs = segment_epochs(lites, gap_days=gap_days, tag_boundaries=tag_ts)
    epoch_tuples = [(e.id, e.start_at, e.end_at) for e in epochs]

    # map sha -> tags (approx by timestamp match within same second is weak;
    # use for-each-ref peeled when possible — tags list is enough for release events)
    pr_links = store.pr_links_by_sha()

    event_commits: list[CommitForEvent] = []
    for c in commits:
        paths = c["paths"]
        types = c["change_types"]
        sha_tags = [name for name, ts in tags if abs(ts - c["authored_at"]) < 2]
        event_commits.append(
            CommitForEvent(
                sha=c["sha"],
                authored_at=c["authored_at"],
                summary=c["summary"],
                body=c["body"],
                is_merge=bool(c["is_merge"]),
                paths=paths,
                change_types=types,
                linked_pr_ids=pr_links.get(c["sha"], []),
                tags=sha_tags,
            )
        )

    events = detect_events(
        event_commits, epoch_tuples, min_event_files=min_event_files
    )

    # Epoch display titles from aggregated event themes (facts, not LLM)
    from repo_chronicle.analyze.summarize import synthesize_epoch_title

    for ep in epochs:
        in_ep = [e for e in events if e.epoch_id == ep.id]
        paths: list[str] = []
        for e in sorted(in_ep, key=lambda x: -x.importance)[:12]:
            paths.extend(e.paths[:30])
        titles = [e.title for e in sorted(in_ep, key=lambda x: -x.importance)[:5]]
        ep.title = synthesize_epoch_title(titles, paths, ep.rank)

    # Decisions
    srcs = [
        CommitDecisionSrc(
            sha=c["sha"],
            summary=c["summary"],
            body=c["body"],
            trailers=c["trailers"],
            paths=c["paths"],
        )
        for c in commits
    ]
    prs = [
        PrDecisionSrc(id=p["id"], title=p["title"], body=p["body"], number=p["number"])
        for p in store.list_pull_requests_raw()
    ]
    hot_paths = store.hot_paths(limit=80)
    decisions = merge_decisions(
        [
            mine_from_adrs(repo_path),
            mine_from_trailers(srcs),
            mine_from_prs(prs),
            mine_from_commit_bodies(srcs),
            mine_inline_from_files(repo_path, hot_paths, limit=100),
        ]
    )

    store.replace_analysis(epochs, events, decisions)
    store.set_meta("analysis_version", ANALYSIS_VERSION)
    return {
        "epochs": len(epochs),
        "events": len(events),
        "decisions": len(decisions),
    }
