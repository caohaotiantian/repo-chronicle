"""Event detection — aggregated milestones from commits (1:N), not raw commits."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone

from repo_chronicle.analyze.summarize import (
    TYPE_FROM_CONV,
    module_themes,
    parse_conventional,
    synthesize_event_summary,
    synthesize_event_title,
)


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
    # presentation (also serializable into export if desired)
    summary: str = ""
    commit_count: int = 1


_BREAKING = re.compile(r"BREAKING CHANGE|!:", re.I)
_NOISE_PREFIX = re.compile(
    r"^\.(doc_project_maintainer|cache|turbo|next)/",
    re.I,
)


def _day_key(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")


def _top_level(path: str) -> str:
    return path.split("/", 1)[0] if path else ""


def _module_keys(paths: list[str]) -> set[str]:
    keys: set[str] = set()
    for p in paths:
        if not p or _NOISE_PREFIX.match(p):
            continue
        parts = [x for x in p.split("/") if x]
        if not parts:
            continue
        if parts[0].startswith(".") and parts[0] not in (".github", ".gitlab"):
            continue
        keys.add(parts[0])
        if len(parts) > 1:
            keys.add(f"{parts[0]}/{parts[1]}")
    return keys


def _path_jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / max(len(a | b), 1)


def _should_cluster(a: CommitForEvent, b: CommitForEvent, *, max_gap_sec: int) -> bool:
    if abs(a.authored_at - b.authored_at) > max_gap_sec:
        return False
    # same PR → always cluster
    if a.linked_pr_ids and set(a.linked_pr_ids) & set(b.linked_pr_ids):
        return True
    pa, pb = set(a.paths), set(b.paths)
    jac = _path_jaccard(pa, pb)
    if jac >= 0.4:
        return True
    ma, mb = _module_keys(a.paths), _module_keys(b.paths)
    ca, cb = parse_conventional(a.summary), parse_conventional(b.summary)
    # same conventional scope + type + some path overlap
    if (
        ca["scope"]
        and ca["scope"] == cb["scope"]
        and ca["type"] == cb["type"]
        and jac >= 0.12
    ):
        return True
    # shared modules and meaningful overlap
    if ma and mb and (ma & mb) and jac >= 0.22:
        return True
    return False


def detect_events(
    commits: list[CommitForEvent],
    epochs: list[tuple[str, int, int]],  # id, start, end
    *,
    min_event_files: int = 8,
    cluster_gap_days: float = 2.5,
) -> list[EventDraft]:
    """Detect *aggregated* milestone events from commits."""
    candidates: list[CommitForEvent] = []
    seen_tops: set[str] | None = None

    for c in sorted(commits, key=lambda x: x.authored_at):
        paths = [p for p in c.paths if p and not _NOISE_PREFIX.match(p)]
        # if all noise, still allow release/breaking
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
        conv = parse_conventional(c.summary)
        if conv["type"] in ("feat", "refactor") and len(paths) >= 3:
            reasons.append("typed")
        if seen_tops is not None and tops - seen_tops:
            if any(ct == "A" for ct in c.change_types):
                reasons.append("structure")
        if seen_tops is None:
            seen_tops = set(tops)
        else:
            seen_tops |= tops

        if reasons:
            # use filtered paths for clustering quality
            c2 = CommitForEvent(
                sha=c.sha,
                authored_at=c.authored_at,
                summary=c.summary,
                body=c.body,
                is_merge=c.is_merge,
                paths=paths or c.paths,
                change_types=c.change_types,
                linked_pr_ids=c.linked_pr_ids,
                tags=c.tags,
            )
            candidates.append(c2)

    max_gap = int(cluster_gap_days * 86400)
    # Union-find style clustering
    parent = {c.sha: c.sha for c in candidates}
    by_sha = {c.sha: c for c in candidates}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    ordered = sorted(candidates, key=lambda x: x.authored_at)
    for i, a in enumerate(ordered):
        for b in ordered[i + 1 :]:
            if b.authored_at - a.authored_at > max_gap:
                break
            if _should_cluster(a, b, max_gap_sec=max_gap):
                union(a.sha, b.sha)

    groups_map: dict[str, list[CommitForEvent]] = defaultdict(list)
    for c in ordered:
        groups_map[find(c.sha)].append(c)

    events: list[EventDraft] = []
    for group in groups_map.values():
        if not group:
            continue
        group = sorted(group, key=lambda x: x.authored_at)
        # split overly large weak clusters (>12) by day buckets
        if len(group) > 12:
            by_day: dict[str, list[CommitForEvent]] = defaultdict(list)
            for g in group:
                by_day[_day_key(g.authored_at)].append(g)
            if len(by_day) > 1:
                for day_group in by_day.values():
                    events.extend(
                        _emit_group(day_group, epochs)
                    )
                continue
        events.extend(_emit_group(group, epochs))

    events.sort(key=lambda e: e.authored_at)
    return events


def _emit_group(
    group: list[CommitForEvent],
    epochs: list[tuple[str, int, int]],
) -> list[EventDraft]:
    group = sorted(group, key=lambda x: x.authored_at)
    if not group:
        return []

    def signal(g: CommitForEvent) -> tuple:
        return (
            1 if g.tags else 0,
            1 if g.linked_pr_ids else 0,
            1 if _BREAKING.search(g.summary) else 0,
            len(g.paths),
            -g.authored_at,
        )

    primary = max(group, key=signal)
    shas = [g.sha for g in group]
    paths = sorted({p for g in group for p in g.paths})
    prs = sorted({p for g in group for p in g.linked_pr_ids})
    tags = [t for g in group for t in g.tags]
    subjects = [g.summary for g in group]
    scopes = [parse_conventional(s)["scope"] for s in subjects]
    types = [parse_conventional(s)["type"] for s in subjects]

    event_type = "other"
    if tags:
        event_type = "release"
    elif any(_BREAKING.search(g.summary) for g in group):
        event_type = "refactor"
    else:
        type_ctr: dict[str, int] = defaultdict(int)
        for t in types:
            if t:
                type_ctr[TYPE_FROM_CONV.get(t, "other")] += 1
        if type_ctr:
            event_type = max(type_ctr.items(), key=lambda x: x[1])[0]
        elif any(g.is_merge for g in group):
            event_type = "milestone"

    score = 0.0
    score += min(len(paths) / 40.0, 0.35)
    score += min((len(group) - 1) * 0.08, 0.25)
    if tags:
        score += 0.3
    if event_type in ("refactor", "feature", "release"):
        score += 0.15
    if prs:
        score += 0.12
    if any(_BREAKING.search(g.summary) for g in group):
        score += 0.2
    themes = module_themes(paths, top_n=3)
    if themes and themes[0]["weight"] >= 3:
        score += 0.05
    # pure fix clusters slightly lower priority for storytelling
    if event_type == "other" and all(
        (parse_conventional(s)["type"] or "") == "fix" for s in subjects
    ):
        score *= 0.85
    importance = min(score, 1.0)

    authored_at = group[len(group) // 2].authored_at
    epoch_id = _epoch_for(authored_at, epochs)

    title = synthesize_event_title(
        subjects,
        event_type=event_type,
        paths=paths,
        commit_count=len(group),
        scopes=scopes,
    )
    if tags:
        title = f"版本发布 · {tags[0]} · {title}"[:160]

    day0 = _day_key(group[0].authored_at)
    day1 = _day_key(group[-1].authored_at)
    range_s = day0 if day0 == day1 else f"{day0} → {day1}"
    summary = synthesize_event_summary(
        subjects,
        event_type=event_type,
        paths=paths,
        commit_count=len(group),
        pr_count=len(prs),
        authored_range=range_s,
    )

    return [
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
            authored_at=authored_at,
            summary=summary,
            commit_count=len(group),
        )
    ]


def _epoch_for(ts: int, epochs: list[tuple[str, int, int]]) -> str | None:
    for eid, start, end in epochs:
        if start <= ts <= end:
            return eid
    return epochs[-1][0] if epochs else None
