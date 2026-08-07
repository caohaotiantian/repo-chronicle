"""High-level explore payloads for event/decision file graphs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from repo_chronicle.git.inspect import (
    GitInspectError,
    cochange_graph,
    file_diff,
    files_for_commits,
    hierarchy_from_files,
)
from repo_chronicle.store.db import Store


def event_detail(store: Store, repo: Path, event_id: str) -> dict[str, Any]:
    row = store._conn.execute(
        """
        SELECT id, title, event_type, primary_sha, shas_json, paths_json,
               linked_pr_ids_json, importance, authored_at
        FROM events WHERE id=?
        """,
        (event_id,),
    ).fetchone()
    if not row:
        raise KeyError(f"event not found: {event_id}")
    shas = json.loads(row["shas_json"] or "[]")
    if row["primary_sha"] and row["primary_sha"] not in shas:
        shas = [row["primary_sha"], *shas]
    files = files_for_commits(repo, shas[:30])
    # Prefer paths stored on event if show is empty
    if not files:
        for p in json.loads(row["paths_json"] or "[]")[:80]:
            files.append(
                {
                    "path": p,
                    "change_type": "M",
                    "additions": 0,
                    "deletions": 0,
                    "commits": shas[:1],
                }
            )
    graph = cochange_graph(repo, shas[:30], max_nodes=36)
    tree = hierarchy_from_files(files)
    return {
        "event": {
            "id": row["id"],
            "title": row["title"],
            "event_type": row["event_type"],
            "primary_sha": row["primary_sha"],
            "shas": shas,
            "linked_pr_ids": json.loads(row["linked_pr_ids_json"] or "[]"),
            "importance": row["importance"],
            "authored_at": row["authored_at"],
        },
        "files": files[:120],
        "cochange": graph,
        "hierarchy": tree,
    }


def decision_detail(store: Store, repo: Path, decision_id: str) -> dict[str, Any]:
    row = store._conn.execute(
        """
        SELECT id, title, context, decision, status, confidence, source_type,
               created_at_commit
        FROM decisions WHERE id=?
        """,
        (decision_id,),
    ).fetchone()
    if not row:
        raise KeyError(f"decision not found: {decision_id}")
    paths = [
        r["path"]
        for r in store._conn.execute(
            "SELECT path FROM decision_paths WHERE decision_id=?",
            (decision_id,),
        ).fetchall()
    ]
    evidence = [
        dict(r)
        for r in store._conn.execute(
            "SELECT kind, ref, quote FROM evidence WHERE decision_id=?",
            (decision_id,),
        ).fetchall()
    ]
    shas = []
    if row["created_at_commit"]:
        shas.append(row["created_at_commit"])
    for e in evidence:
        if e["kind"] == "commit" and e["ref"] and e["ref"] not in shas:
            shas.append(e["ref"])
    files = files_for_commits(repo, shas[:20]) if shas else []
    if paths and not files:
        files = [
            {
                "path": p,
                "change_type": "M",
                "additions": 0,
                "deletions": 0,
                "commits": shas[:1],
            }
            for p in paths[:80]
        ]
    # restrict cochange to decision paths when possible
    graph = cochange_graph(repo, shas[:20], max_nodes=36)
    if paths:
        want = set(paths)
        graph["nodes"] = [n for n in graph["nodes"] if n["id"] in want] or graph["nodes"]
        ids = {n["id"] for n in graph["nodes"]}
        graph["edges"] = [
            e
            for e in graph["edges"]
            if e["source"] in ids and e["target"] in ids
        ]
    tree = hierarchy_from_files(files)
    return {
        "decision": {
            "id": row["id"],
            "title": row["title"],
            "context": row["context"],
            "decision": row["decision"],
            "status": row["status"],
            "confidence": row["confidence"],
            "source_type": row["source_type"],
            "created_at_commit": row["created_at_commit"],
            "paths": paths,
            "evidence": evidence,
        },
        "files": files[:120],
        "cochange": graph,
        "hierarchy": tree,
        "shas": shas,
    }


def get_diff(repo: Path, sha: str, path: str) -> dict[str, Any]:
    try:
        return file_diff(repo, sha, path)
    except GitInspectError as e:
        return {
            "sha": sha,
            "path": path,
            "diff": f"(无法生成 diff: {e})",
            "additions": 0,
            "deletions": 0,
            "line_count": 0,
            "error": str(e),
        }
