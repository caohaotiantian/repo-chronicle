"""Co-change impact analysis and communities (GitNexus-style impact, git facts).

Builds an undirected co-change graph from commit_files, walks BFS impact,
and clusters with simple label propagation. No AST / call graph.
"""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any

from repo_chronicle.analyze.layers import match_layer
from repo_chronicle.store.db import Store


def build_cochange_from_store(
    store: Store,
    *,
    max_commits: int = 800,
    max_nodes: int = 80,
    min_edge_weight: int = 1,
    path_prefix: str | None = None,
    force_include: list[str] | None = None,
) -> dict[str, Any]:
    """Aggregate co-change edges from indexed commit_files."""
    # Recent commits by authored_at
    rows = store._conn.execute(
        """
        SELECT c.sha
        FROM commits c
        ORDER BY c.authored_at DESC
        LIMIT ?
        """,
        (max_commits,),
    ).fetchall()
    shas = [r["sha"] for r in rows]
    if not shas:
        return {"nodes": [], "edges": [], "commit_sample": 0}

    pair: dict[tuple[str, str], int] = defaultdict(int)
    degree: dict[str, int] = defaultdict(int)
    for sha in shas:
        files = store._conn.execute(
            "SELECT path FROM commit_files WHERE sha=?",
            (sha,),
        ).fetchall()
        paths = sorted(
            {
                f["path"]
                for f in files
                if f["path"]
                and (
                    not path_prefix
                    or f["path"] == path_prefix
                    or f["path"].startswith(path_prefix.rstrip("/") + "/")
                )
            }
        )
        # Cap pairs per commit for huge commits (keep highest degree later via force)
        if len(paths) > 40:
            paths = paths[:40]
        for p in paths:
            degree[p] += 1
        for i, a in enumerate(paths):
            for b in paths[i + 1 :]:
                pair[(a, b)] += 1

    top = [p for p, _ in sorted(degree.items(), key=lambda x: -x[1])[:max_nodes]]
    # Always keep seed paths so impact walk is not empty for cold files
    for seed in force_include or []:
        if not seed:
            continue
        if seed in degree and seed not in top:
            top.append(seed)
        else:
            for p in degree:
                if p == seed or p.startswith(seed.rstrip("/") + "/"):
                    if p not in top:
                        top.append(p)
                    if len(top) >= max_nodes + 20:
                        break
    top_set = set(top)
    nodes = []
    for p in top:
        layer = match_layer(p)
        nodes.append(
            {
                "id": p,
                "label": p.split("/")[-1] or p,
                "path": p,
                "degree": degree[p],
                "layer": layer["id"],
                "layer_name": layer["name"],
                "color": layer["color"],
            }
        )
    edges = []
    for (a, b), w in pair.items():
        if w < min_edge_weight:
            continue
        if a in top_set and b in top_set:
            edges.append({"source": a, "target": b, "weight": w})
    edges.sort(key=lambda e: -e["weight"])
    return {
        "nodes": nodes,
        "edges": edges[:300],
        "commit_sample": len(shas),
    }


def _adj(edges: list[dict[str, Any]]) -> dict[str, list[tuple[str, int]]]:
    g: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for e in edges:
        w = int(e.get("weight") or 1)
        s, t = e["source"], e["target"]
        g[s].append((t, w))
        g[t].append((s, w))
    return g


def impact_walk(
    graph: dict[str, Any],
    seed: str,
    *,
    depth: int = 2,
    direction: str = "both",  # co-change is undirected; kept for CLI symmetry
) -> dict[str, Any]:
    """BFS impact from seed path (exact or prefix match to node ids)."""
    nodes = {n["id"]: n for n in graph.get("nodes") or []}
    if not nodes:
        return {
            "seed": seed,
            "matched": None,
            "nodes": [],
            "edges": [],
            "depth": depth,
            "direction": direction,
            "blast_radius": 0,
        }

    # resolve seed: exact, then prefix, then substring
    matched = seed if seed in nodes else None
    if not matched:
        cands = [p for p in nodes if p == seed or p.startswith(seed.rstrip("/") + "/")]
        if not cands:
            cands = [p for p in nodes if seed in p]
        if cands:
            # prefer highest degree
            matched = max(cands, key=lambda p: nodes[p].get("degree") or 0)

    if not matched:
        return {
            "seed": seed,
            "matched": None,
            "nodes": [],
            "edges": [],
            "depth": depth,
            "direction": direction,
            "blast_radius": 0,
            "note": "no matching path in co-change graph; try a hotter path",
        }

    adj = _adj(graph.get("edges") or [])
    dist: dict[str, int] = {matched: 0}
    strength: dict[str, float] = {matched: 1.0}
    q: deque[str] = deque([matched])
    while q:
        cur = q.popleft()
        if dist[cur] >= depth:
            continue
        for nb, w in adj.get(cur, []):
            nd = dist[cur] + 1
            if nb not in dist or nd < dist[nb]:
                dist[nb] = nd
                # accumulate edge weight decay by hop
                strength[nb] = max(
                    strength.get(nb, 0),
                    strength[cur] * min(1.0, w / 5.0) * (0.7**dist[cur]),
                )
                q.append(nb)

    impact_nodes = []
    for nid, d in sorted(dist.items(), key=lambda x: (x[1], -strength.get(x[0], 0))):
        n = dict(nodes[nid])
        n["hop"] = d
        n["impact_score"] = round(strength.get(nid, 0), 4)
        n["is_seed"] = nid == matched
        impact_nodes.append(n)

    id_set = set(dist)
    impact_edges = [
        e
        for e in (graph.get("edges") or [])
        if e["source"] in id_set and e["target"] in id_set
    ]
    return {
        "seed": seed,
        "matched": matched,
        "nodes": impact_nodes,
        "edges": impact_edges,
        "depth": depth,
        "direction": direction,
        "blast_radius": max(0, len(impact_nodes) - 1),
    }


def label_communities(
    graph: dict[str, Any], *, max_iter: int = 20
) -> list[dict[str, Any]]:
    """Simple label propagation communities on co-change graph."""
    nodes = [n["id"] for n in graph.get("nodes") or []]
    if not nodes:
        return []
    adj = _adj(graph.get("edges") or [])
    label = {n: n for n in nodes}
    for _ in range(max_iter):
        changed = False
        # deterministic order by degree desc
        order = sorted(
            nodes,
            key=lambda n: -sum(w for _, w in adj.get(n, [])),
        )
        for n in order:
            votes: dict[str, float] = defaultdict(float)
            for nb, w in adj.get(n, []):
                votes[label[nb]] += w
            if not votes:
                continue
            best = max(votes.items(), key=lambda x: (x[1], x[0]))[0]
            if best != label[n]:
                label[n] = best
                changed = True
        if not changed:
            break

    groups: dict[str, list[str]] = defaultdict(list)
    for n, lab in label.items():
        groups[lab].append(n)

    communities = []
    for i, (_lab, members) in enumerate(
        sorted(groups.items(), key=lambda x: -len(x[1]))
    ):
        if len(members) < 2:
            continue
        # name by common path prefix
        parts = [m.split("/") for m in members]
        prefix = []
        for segs in zip(*parts):
            if len(set(segs)) == 1:
                prefix.append(segs[0])
            else:
                break
        name = "/".join(prefix) if prefix else members[0].split("/")[0]
        layer = match_layer(members[0])
        communities.append(
            {
                "id": f"comm-{i}",
                "label": name or f"cluster-{i}",
                "size": len(members),
                "members": members[:40],
                "layer": layer["id"],
            }
        )
    return communities


def query_impact(
    store: Store,
    path: str,
    *,
    depth: int = 2,
    max_commits: int = 800,
) -> dict[str, Any]:
    graph = build_cochange_from_store(
        store,
        max_commits=max_commits,
        max_nodes=100,
        force_include=[path],
    )
    walk = impact_walk(graph, path, depth=depth)
    # related events touching seed or impact nodes
    seed = walk.get("matched") or path
    impact_ids = sorted({n["id"] for n in walk.get("nodes") or []})
    impact_set = set(impact_ids)
    impact_sample = impact_ids[:20]
    events = []
    for ev in store.query_timeline(limit=200).get("events") or []:
        paths = ev.get("paths") or []
        if any(
            p == seed
            or p.startswith(seed.rstrip("/") + "/")
            or p in impact_set
            or any(
                p == iid or p.startswith(iid.rstrip("/") + "/")
                for iid in impact_sample
            )
            for p in paths
        ):
            events.append(
                {
                    "id": ev["id"],
                    "title": ev["title"],
                    "authored_at": ev.get("authored_at"),
                    "importance": ev.get("importance"),
                }
            )
        if len(events) >= 12:
            break
    return {
        **walk,
        "blast_radius": int(walk.get("blast_radius") or 0),
        "graph_stats": {
            "nodes": len(graph.get("nodes") or []),
            "edges": len(graph.get("edges") or []),
            "commit_sample": graph.get("commit_sample"),
        },
        "communities": label_communities(graph)[:12],
        "related_events": events,
    }
