"""Precompute Gource-like animation frames — docs/contracts/animation.md."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from repo_chronicle.store.db import Store


def build_animation(
    store: Store, config: dict[str, Any], out_dir: Path
) -> dict[str, Any]:
    anim_cfg = config.get("animation", {})
    max_paths = int(anim_cfg.get("max_paths", 2000))
    sample_every = max(1, int(anim_cfg.get("sample_every_n_commits", 1)))
    max_keyframes = int(anim_cfg.get("max_keyframes", 5000))

    commits = store._conn.execute(
        """
        SELECT sha, authored_at, author_name, author_email
        FROM commits ORDER BY authored_at ASC, sha ASC
        """
    ).fetchall()

    # author colors
    authors: dict[str, dict[str, str]] = {}
    palette = [
        "#4e79a7",
        "#f28e2b",
        "#e15759",
        "#76b7b2",
        "#59a14f",
        "#edc948",
        "#b07aa1",
        "#ff9da7",
    ]
    for c in commits:
        key = c["author_email"] or c["author_name"]
        if key not in authors:
            authors[key] = {
                "id": f"a{len(authors)}",
                "name": c["author_name"] or key,
                "color": palette[len(authors) % len(palette)],
            }

    # path churn for filtering
    path_counts: dict[str, int] = {}
    for r in store._conn.execute(
        "SELECT path, COUNT(*) AS n FROM commit_files GROUP BY path"
    ).fetchall():
        path_counts[r["path"]] = int(r["n"])
    keep = set(
        p
        for p, _ in sorted(path_counts.items(), key=lambda x: -x[1])[:max_paths]
    )

    events = store.query_timeline(limit=500)["events"]
    # map authored times to commit index later
    event_markers = []

    frames: list[dict[str, Any]] = []
    i_frame = 0
    for idx, c in enumerate(commits):
        if idx % sample_every != 0 and idx != len(commits) - 1:
            continue
        if i_frame >= max_keyframes:
            break
        author = authors.get(c["author_email"] or c["author_name"])
        author_id = author["id"] if author else "a0"
        files = store._conn.execute(
            "SELECT path, change_type, old_path FROM commit_files WHERE sha=?",
            (c["sha"],),
        ).fetchall()
        ops = []
        for f in files:
            path = f["path"]
            if path not in keep and f["change_type"] != "D":
                path = "…/(other)"
            op = {
                "A": "add",
                "M": "mod",
                "D": "del",
                "R": "ren",
            }.get(f["change_type"], "mod")
            entry: dict[str, Any] = {
                "op": op,
                "path": path,
                "author_id": author_id,
            }
            if op == "ren" and f["old_path"]:
                entry["old_path"] = f["old_path"]
            ops.append(entry)
        frames.append(
            {
                "i": i_frame,
                "t": idx,
                "sha": c["sha"],
                "ops": ops,
            }
        )
        i_frame += 1

    sha_to_t = {c["sha"]: i for i, c in enumerate(commits)}
    for ev in events:
        sha = ev.get("primary_sha") or ""
        t = sha_to_t.get(sha, 0)
        paths = ev.get("paths") or []
        prefix = paths[0].split("/")[0] + "/" if paths else ""
        event_markers.append(
            {
                "id": ev["id"],
                "t": t,
                "label": (ev.get("title") or "")[:80],
                "path_prefix": prefix,
            }
        )

    t1 = max(len(commits) - 1, 0)
    manifest = {
        "animation_version": 1,
        "repo": store.repo_path.name,
        "t0": 0,
        "t1": t1,
        "time_unit": "commit_index",
        "duration_ms": min(max(t1 * 80, 5000), 180000),
        "max_paths": max_paths,
        "keyframe_count": len(frames),
        "coords": "radial_v1",
        "events": event_markers,
        "authors": list(authors.values()),
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    man_path = out_dir / "manifest.json"
    frames_path = out_dir / "frames.ndjson"
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    with frames_path.open("w", encoding="utf-8") as f:
        for fr in frames:
            f.write(json.dumps(fr, ensure_ascii=False) + "\n")

    return {
        "files": ["animation/manifest.json", "animation/frames.ndjson"],
        "keyframe_count": len(frames),
    }
