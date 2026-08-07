"""Evolution map data: module-level treemap snapshots + timeline (not ring dots)."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from repo_chronicle.store.db import Store


def _module_of(path: str, depth: int = 2) -> str:
    parts = [p for p in path.replace("\\", "/").split("/") if p and p != "…"]
    if not parts:
        return "(root)"
    if parts[0] in {".", ".."}:
        parts = parts[1:]
    return "/".join(parts[:depth]) if parts else "(root)"


def build_animation(
    store: Store, config: dict[str, Any], out_dir: Path
) -> dict[str, Any]:
    """Build interactive evolution payloads.

    - frames.ndjson: per-keyframe module churn (for treemap sizes)
    - manifest.json: timeline, authors, events, PRs markers
    """
    anim_cfg = config.get("animation", {})
    sample_every = max(1, int(anim_cfg.get("sample_every_n_commits", 1)))
    max_keyframes = int(anim_cfg.get("max_keyframes", 5000))
    module_depth = int(anim_cfg.get("module_depth", 2))
    max_modules = int(anim_cfg.get("max_modules", 24))

    commits = store._conn.execute(
        """
        SELECT sha, authored_at, author_name, author_email, summary
        FROM commits ORDER BY authored_at ASC, sha ASC
        """
    ).fetchall()

    authors: dict[str, dict[str, str]] = {}
    palette = [
        "#6cb6ff",
        "#3dd68c",
        "#c9a6ff",
        "#e8b84a",
        "#ff7b82",
        "#76b7b2",
        "#f28e2b",
        "#b07aa1",
    ]
    for c in commits:
        key = c["author_email"] or c["author_name"]
        if key not in authors:
            authors[key] = {
                "id": f"a{len(authors)}",
                "name": c["author_name"] or key,
                "color": palette[len(authors) % len(palette)],
            }

    # cumulative module touch weights
    module_weight: dict[str, float] = defaultdict(float)
    frames: list[dict[str, Any]] = []
    i_frame = 0
    sha_to_t: dict[str, int] = {}

    for idx, c in enumerate(commits):
        sha_to_t[c["sha"]] = idx
        files = store._conn.execute(
            """
            SELECT path, change_type, additions, deletions
            FROM commit_files WHERE sha=?
            """,
            (c["sha"],),
        ).fetchall()
        delta: dict[str, dict[str, float]] = defaultdict(
            lambda: {"churn": 0.0, "files": 0.0, "adds": 0.0, "dels": 0.0}
        )
        for f in files:
            mod = _module_of(f["path"] or "", module_depth)
            churn = float((f["additions"] or 0) + (f["deletions"] or 0)) or 1.0
            delta[mod]["churn"] += churn
            delta[mod]["files"] += 1
            delta[mod]["adds"] += float(f["additions"] or 0)
            delta[mod]["dels"] += float(f["deletions"] or 0)
            module_weight[mod] += churn

        if idx % sample_every != 0 and idx != len(commits) - 1:
            continue
        if i_frame >= max_keyframes:
            break

        # keep top modules by cumulative weight + this frame's hot modules
        top = {
            m
            for m, _ in sorted(module_weight.items(), key=lambda x: -x[1])[:max_modules]
        }
        top |= set(list(delta.keys())[: max_modules // 2])
        modules = []
        for m in sorted(top):
            w = module_weight.get(m, 0.0)
            d = delta.get(m, {"churn": 0, "files": 0, "adds": 0, "dels": 0})
            modules.append(
                {
                    "id": m,
                    "weight": round(w, 2),
                    "delta": round(float(d["churn"]), 2),
                    "files": int(d["files"]),
                    "adds": int(d["adds"]),
                    "dels": int(d["dels"]),
                }
            )
        modules.sort(key=lambda x: -x["weight"])

        author = authors.get(c["author_email"] or c["author_name"])
        frames.append(
            {
                "i": i_frame,
                "t": idx,
                "sha": c["sha"],
                "summary": (c["summary"] or "")[:120],
                "author_id": author["id"] if author else "a0",
                "authored_at": datetime.fromtimestamp(
                    int(c["authored_at"] or 0), tz=timezone.utc
                ).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "modules": modules,
            }
        )
        i_frame += 1

    events = store.query_timeline(limit=500)["events"]
    event_markers = []
    for ev in events:
        sha = ev.get("primary_sha") or ""
        t = sha_to_t.get(sha, 0)
        prs = ev.get("linked_pr_ids") or []
        event_markers.append(
            {
                "id": ev["id"],
                "t": t,
                "label": (ev.get("title") or "")[:80],
                "event_type": ev.get("event_type"),
                "importance": ev.get("importance") or 0,
                "linked_pr_ids": prs,
            }
        )

    # PR markers by merge / linked commit
    pr_markers = []
    for pr in store.list_pull_requests_export(limit=80):
        t = None
        for sha in pr.get("linked_commit_shas") or []:
            if sha in sha_to_t:
                t = sha_to_t[sha]
                break
        if t is None and pr.get("merged_at"):
            # nearest commit by time
            mt = int(pr["merged_at"])
            best = None
            best_d = 10**18
            for c in commits:
                d = abs(int(c["authored_at"] or 0) - mt)
                if d < best_d:
                    best_d = d
                    best = sha_to_t.get(c["sha"])
            t = best if best is not None else 0
        if t is None:
            t = 0
        pr_markers.append(
            {
                "id": pr["id"],
                "t": t,
                "number": pr["number"],
                "title": (pr.get("title") or "")[:100],
                "url": pr.get("url"),
                "state": pr.get("state"),
            }
        )

    t1 = max(len(commits) - 1, 0)
    manifest = {
        "animation_version": 2,
        "kind": "module_treemap",
        "repo": store.repo_path.name,
        "repo_path": str(store.repo_path),
        "t0": 0,
        "t1": t1,
        "time_unit": "commit_index",
        "duration_ms": min(max(t1 * 60, 8000), 180000),
        "keyframe_count": len(frames),
        "module_depth": module_depth,
        "coords": "treemap_v1",
        "events": event_markers,
        "pull_requests": pr_markers,
        "authors": list(authors.values()),
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    man_path = out_dir / "manifest.json"
    frames_path = out_dir / "frames.ndjson"
    man_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with frames_path.open("w", encoding="utf-8") as f:
        for fr in frames:
            f.write(json.dumps(fr, ensure_ascii=False) + "\n")

    return {
        "files": ["animation/manifest.json", "animation/frames.ndjson"],
        "keyframe_count": len(frames),
    }
