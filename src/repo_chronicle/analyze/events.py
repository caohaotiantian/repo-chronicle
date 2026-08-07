"""Event detection — docs/contracts/analysis.md v1."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class CommitForEvent:
    sha: str
    authored_at: int
    summary: str
    body: str
    is_merge: bool
    paths: list[str]
    change_types: list[str]  # parallel to paths
    linked_pr_ids: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


@dataclass
class EventDraft:
    id: str
    epoch_id: str | None
    title: str
    event_type: str
    primary_sha: str
    shas: list[str]
    paths: list[str]
    linked_pr_ids: list[str]
    importance: float
    authored_at: int


_BREAKING = re.compile(r"BREAKING CHANGE|!:", re.I)
_TYPE = re.compile(
    r"^(?P<type>feat|fix|refactor|docs|infra|chore|perf|test|build|ci)(\(.+\))?!?:\s*",
    re.I,
)


def _day_key(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")


def _top_level(path: str) -> str:
    return path.split("/", 1)[0] if path else ""


def detect_events(
    commits: list[CommitForEvent],
    epochs: list[tuple[str, int, int]],  # id, start, end
    *,
    min_event_files: int = 8,
) -> list[EventDraft]:
    """Detect milestone events from commits."""
    candidates: list[CommitForEvent] = []
    seen_tops: set[str] | None = None

    for c in sorted(commits, key=lambda x: x.authored_at):
        paths = c.paths
        tops = {_top_level(p) for p in paths if p}
        reasons: list[str] = []

        if c.tags:
            reasons.append("release")
        if _BREAKING.search(c.summary) or _BREAKING.search(c.body or ""):
            reasons.append("breaking")
        if len(paths) >= min_event_files:
            reasons.append("large")
        if c.is_merge and len(paths) >= 5:
            reasons.append("merge")
        if c.linked_pr_ids:
            reasons.append("pr")
        if seen_tops is not None and tops - seen_tops:
            # new top-level directory
            if any(ct == "A" for ct in c.change_types):
                reasons.append("structure")
        if seen_tops is None:
            seen_tops = set(tops)
        else:
            seen_tops |= tops

        if reasons:
            candidates.append(c)

    # Cluster same calendar day with >=50% path overlap
    clusters: list[list[CommitForEvent]] = []
    used: set[str] = set()
    for c in candidates:
        if c.sha in used:
            continue
        group = [c]
        used.add(c.sha)
        day = _day_key(c.authored_at)
        c_paths = set(c.paths)
        for o in candidates:
            if o.sha in used:
                continue
            if _day_key(o.authored_at) != day:
                continue
            o_paths = set(o.paths)
            if not c_paths or not o_paths:
                continue
            overlap = len(c_paths & o_paths) / max(len(c_paths | o_paths), 1)
            if overlap >= 0.5:
                group.append(o)
                used.add(o.sha)
        clusters.append(group)

    events: list[EventDraft] = []
    for group in clusters:
        primary = min(group, key=lambda x: x.authored_at)
        shas = [g.sha for g in group]
        paths = sorted({p for g in group for p in g.paths})
        prs = sorted({p for g in group for p in g.linked_pr_ids})
        tags = [t for g in group for t in g.tags]

        event_type = "other"
        if tags:
            event_type = "release"
        elif any(_BREAKING.search(g.summary) for g in group):
            event_type = "refactor"
        else:
            m = _TYPE.match(primary.summary)
            if m:
                t = m.group("type").lower()
                event_type = {
                    "feat": "feature",
                    "fix": "other",
                    "refactor": "refactor",
                    "docs": "docs",
                    "infra": "infra",
                    "build": "infra",
                    "ci": "infra",
                    "chore": "infra",
                }.get(t, "other")
            elif any(g.is_merge for g in group):
                event_type = "milestone"

        # importance 0-1
        score = 0.0
        score += min(len(paths) / 50.0, 0.4)
        if tags:
            score += 0.3
        if event_type in ("refactor", "feature"):
            score += 0.15
        if prs:
            score += 0.1
        if any(_BREAKING.search(g.summary) for g in group):
            score += 0.2
        importance = min(score, 1.0)

        epoch_id = _epoch_for(primary.authored_at, epochs)
        title = primary.summary[:120] if primary.summary else primary.sha[:8]
        if tags:
            title = f"Release {tags[0]}: {title}"

        events.append(
            EventDraft(
                id=f"evt-{primary.sha[:8]}",
                epoch_id=epoch_id,
                title=title,
                event_type=event_type,
                primary_sha=primary.sha,
                shas=shas,
                paths=paths[:200],
                linked_pr_ids=prs,
                importance=importance,
                authored_at=primary.authored_at,
            )
        )

    events.sort(key=lambda e: e.authored_at)
    return events


def _epoch_for(ts: int, epochs: list[tuple[str, int, int]]) -> str | None:
    for eid, start, end in epochs:
        if start <= ts <= end:
            return eid
    return epochs[-1][0] if epochs else None
