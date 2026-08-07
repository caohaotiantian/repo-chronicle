"""High-level query entrypoints used by CLI."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from repo_chronicle.config import db_path, load_config
from repo_chronicle.store.db import Store


def _store(repo_path: Path) -> Store:
    repo_path = repo_path.resolve()
    if not db_path(repo_path).is_file():
        raise FileNotFoundError("not initialized; run repo-chronicle init")
    return Store(repo_path, create=False)


def query_timeline(
    repo_path: Path,
    *,
    since: str | None = None,
    until: str | None = None,
    path: str | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    with _store(repo_path) as store:
        return store.query_timeline(
            since=since, until=until, path=path, limit=limit
        )


def query_why(
    repo_path: Path,
    *,
    path: str | None = None,
    q: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    with _store(repo_path) as store:
        return store.query_why(path=path, q=q, limit=limit)


def query_history(
    repo_path: Path, path: str, *, limit: int = 100
) -> dict[str, Any]:
    with _store(repo_path) as store:
        return store.query_history(path, limit=limit)


def query_search(
    repo_path: Path, text: str, *, limit: int = 30
) -> dict[str, Any]:
    with _store(repo_path) as store:
        return store.query_search(text, limit=limit)


def query_impact(
    repo_path: Path,
    path: str,
    *,
    depth: int = 2,
) -> dict[str, Any]:
    from repo_chronicle.analyze.impact import query_impact as _impact

    with _store(repo_path) as store:
        return _impact(store, path, depth=depth)


def query_tour(repo_path: Path, *, max_steps: int = 12) -> dict[str, Any]:
    from repo_chronicle.analyze.tour import build_evolution_tour

    with _store(repo_path) as store:
        return build_evolution_tour(store, max_steps=max_steps)


def query_cochange(
    repo_path: Path, *, max_nodes: int = 60
) -> dict[str, Any]:
    from repo_chronicle.analyze.impact import (
        build_cochange_from_store,
        label_communities,
    )
    from repo_chronicle.analyze.layers import layer_legend

    with _store(repo_path) as store:
        graph = build_cochange_from_store(store, max_nodes=max_nodes)
        return {
            **graph,
            "communities": label_communities(graph)[:16],
            "layers": layer_legend(),
        }
