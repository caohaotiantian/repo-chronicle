from __future__ import annotations

import subprocess
from pathlib import Path

from repo_chronicle.pipeline import init_repo
from repo_chronicle.query_api import query_history, query_search, query_timeline, query_why
from repo_chronicle.store.db import Store


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def _build_repo(tmp: Path) -> Path:
    repo = tmp / "proj"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "d@e.f")
    _git(repo, "config", "user.name", "Dev")
    # epoch 0
    (repo / "README.md").write_text("# x\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "chore: bootstrap")

    (repo / "src").mkdir()
    for i in range(10):
        (repo / "src" / f"m{i}.py").write_text(f"x={i}\n", encoding="utf-8")
    _git(repo, "add", "src")
    msg = """feat: large module drop

Constraint: Keep modules flat
Rejected: nested packages | premature
"""
    _git(repo, "commit", "-m", msg)

    # ADR
    adr = repo / "docs" / "adr"
    adr.mkdir(parents=True)
    (adr / "0001-use-sqlite.md").write_text(
        "# Use SQLite\n\n## Context\nNeed local index\n\n## Decision\nUse SQLite\n\n## Consequences\nSimple ops\n",
        encoding="utf-8",
    )
    _git(repo, "add", "docs")
    _git(repo, "commit", "-m", "docs: add ADR for sqlite")
    return repo


def test_analysis_and_queries(tmp_path: Path) -> None:
    repo = _build_repo(tmp_path)
    result = init_repo(repo)
    assert result.commits_indexed >= 3
    with Store(repo) as store:
        assert store.get_meta("analysis_version") == "1"
        epochs = store.list_epochs()
        # at least one epoch
        assert len(epochs) >= 1
        # events should include large file commit
        tl = store.query_timeline()
        assert tl["total"] >= 1
        why = store.query_why(q="SQLite")
        assert why["total"] >= 1
        assert any(d["source_type"] == "adr" for d in why["decisions"])
        trailer_why = store.query_why(q="flat")
        assert any(d["source_type"] == "trailer" for d in trailer_why["decisions"])

    hist = query_history(repo, "src/m0.py")
    assert hist["total"] >= 1
    search = query_search(repo, "bootstrap")
    assert search["total"] >= 1
    timeline = query_timeline(repo)
    assert timeline["total"] >= 1
