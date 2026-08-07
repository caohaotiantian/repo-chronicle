"""Local git inspection: files, co-change, unified diffs."""

from __future__ import annotations

import re
import subprocess
from collections import defaultdict
from pathlib import Path
from typing import Any


class GitInspectError(RuntimeError):
    pass


def _run(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), "-c", "core.quotepath=false", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        raise GitInspectError(proc.stderr.strip() or f"git {' '.join(args)} failed")
    return proc.stdout


def files_for_commits(repo: Path, shas: list[str]) -> list[dict[str, Any]]:
    """Aggregate file changes across commits (A/M/D/R + churn)."""
    agg: dict[str, dict[str, Any]] = {}
    for sha in shas:
        if not sha:
            continue
        # name-status and numstat must be separate calls; combining drops one.
        try:
            status_out = _run(repo, "show", "--name-status", "--format=", sha)
            num_out = _run(repo, "show", "--numstat", "--format=", sha)
        except GitInspectError:
            continue
        status: dict[str, tuple[str, str | None]] = {}
        stats: dict[str, tuple[int, int]] = {}
        for line in status_out.splitlines():
            if not line.strip() or not re.match(r"^[AMDCRTUX]", line):
                continue
            parts = line.split("\t")
            code = parts[0][0]
            if code in ("R", "C") and len(parts) >= 3:
                status[parts[2]] = (code, parts[1])
            elif len(parts) >= 2:
                status[parts[1]] = (code, None)
        for line in num_out.splitlines():
            if not re.match(r"^(-|\d+)\t(-|\d+)\t", line):
                continue
            parts = line.split("\t")
            if len(parts) < 3:
                continue
            add = 0 if parts[0] == "-" else int(parts[0])
            dele = 0 if parts[1] == "-" else int(parts[1])
            path = parts[-1]
            stats[path] = (add, dele)
        paths = set(status) | set(stats)
        for path in paths:
            code, old = status.get(path, ("M", None))
            a, d = stats.get(path, (0, 0))
            cur = agg.setdefault(
                path,
                {
                    "path": path,
                    "change_type": code,
                    "additions": 0,
                    "deletions": 0,
                    "commits": [],
                    "old_path": old,
                },
            )
            cur["additions"] += a
            cur["deletions"] += d
            if sha not in cur["commits"]:
                cur["commits"].append(sha)
            # prefer non-M if we saw A/D/R
            if code in ("A", "D", "R") or cur["change_type"] == "M":
                cur["change_type"] = code
            if old:
                cur["old_path"] = old
    files = list(agg.values())
    files.sort(
        key=lambda f: -(int(f["additions"]) + int(f["deletions"]) + 1),
    )
    return files


def cochange_graph(
    repo: Path, shas: list[str], *, max_nodes: int = 40
) -> dict[str, Any]:
    """Build co-change graph: edge weight = times two files changed in same commit."""
    pair: dict[tuple[str, str], int] = defaultdict(int)
    degree: dict[str, int] = defaultdict(int)
    for sha in shas:
        if not sha:
            continue
        try:
            out = _run(repo, "show", "--name-only", "--format=", sha)
        except GitInspectError:
            continue
        paths = sorted(
            {
                ln.strip()
                for ln in out.splitlines()
                if ln.strip() and not ln.startswith(" ")
            }
        )
        for p in paths:
            degree[p] += 1
        for i, a in enumerate(paths):
            for b in paths[i + 1 :]:
                pair[(a, b)] += 1

    # top nodes by degree
    top = [
        p
        for p, _ in sorted(degree.items(), key=lambda x: -x[1])[:max_nodes]
    ]
    top_set = set(top)
    nodes = [
        {
            "id": p,
            "label": p.split("/")[-1] or p,
            "path": p,
            "degree": degree[p],
        }
        for p in top
    ]
    edges = []
    for (a, b), w in pair.items():
        if a in top_set and b in top_set and w > 0:
            edges.append({"source": a, "target": b, "weight": w})
    edges.sort(key=lambda e: -e["weight"])
    return {"nodes": nodes, "edges": edges[:200]}


def file_diff(repo: Path, sha: str, path: str) -> dict[str, Any]:
    """Unified diff for path at commit (vs parent)."""
    # Try normal parent diff
    try:
        out = _run(repo, "show", "--format=", sha, "--", path)
        if not out.strip():
            # rename / first parent
            out = _run(
                repo,
                "diff",
                f"{sha}^!",
                "--",
                path,
            )
    except GitInspectError as e:
        # root commit
        try:
            out = _run(repo, "show", "--format=", sha, "--", path)
        except GitInspectError:
            raise e

    lines = out.splitlines()
    # strip binary notice length
    if len(out) > 200_000:
        out = out[:200_000] + "\n… [truncated]"
        lines = out.splitlines()

    adds = sum(1 for ln in lines if ln.startswith("+") and not ln.startswith("+++"))
    dels = sum(1 for ln in lines if ln.startswith("-") and not ln.startswith("---"))
    return {
        "sha": sha,
        "path": path,
        "diff": out,
        "additions": adds,
        "deletions": dels,
        "line_count": len(lines),
    }


def hierarchy_from_files(
    files: list[dict[str, Any]], *, max_depth: int = 4
) -> dict[str, Any]:
    """Build nested tree {name, path, children, value} for sunburst/icicle."""

    def ensure(node: dict, parts: list[str], full: str, value: float) -> None:
        if not parts:
            node["value"] = node.get("value", 0) + value
            node["path"] = full
            return
        head, *rest = parts
        children = node.setdefault("children", {})
        child = children.setdefault(
            head, {"name": head, "path": "", "value": 0, "children": {}}
        )
        ensure(child, rest, full, value)

    root: dict[str, Any] = {"name": "root", "path": "", "value": 0, "children": {}}
    for f in files:
        path = f.get("path") or ""
        parts = [p for p in path.split("/") if p][:max_depth]
        if not parts:
            continue
        val = float(f.get("additions", 0) + f.get("deletions", 0)) or 1.0
        ensure(root, parts, path, val)

    def finalize(node: dict) -> dict:
        kids = node.get("children") or {}
        if kids:
            children = [finalize(c) for c in kids.values()]
            node["children"] = children
            node["value"] = sum(c["value"] for c in children) or node.get("value", 0)
        else:
            node.pop("children", None)
        return {
            "name": node["name"],
            "path": node.get("path") or node["name"],
            "value": node.get("value", 0),
            **(
                {"children": node["children"]}
                if node.get("children")
                else {}
            ),
        }

    return finalize(root)
