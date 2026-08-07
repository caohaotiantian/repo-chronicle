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
