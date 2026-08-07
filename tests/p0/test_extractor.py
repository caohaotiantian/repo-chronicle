from __future__ import annotations

import subprocess
from pathlib import Path

from repo_chronicle.git.extractor import extract_commits
from repo_chronicle.pipeline import init_repo, overview, update_repo
from repo_chronicle.store.db import Store


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def _init_mini_repo(root: Path) -> Path:
    repo = root / "mini"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "dev@example.com")
    _git(repo, "config", "user.name", "Dev")
    (repo / "README.md").write_text("# mini\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "chore: initial commit")
    (repo / "src").mkdir()
    (repo / "src" / "main.py").write_text("print('hi')\n", encoding="utf-8")
    _git(repo, "add", "src/main.py")
    msg = """feat: add main

Constraint: Keep it simple
"""
    _git(repo, "commit", "-m", msg)
    return repo


def test_extract_commits(tmp_path: Path) -> None:
    repo = _init_mini_repo(tmp_path)
    stats = extract_commits(repo)
    assert len(stats.commits) == 2
    assert stats.head
    shas = {c.sha for c in stats.commits}
    assert stats.head in shas
    # newest first
    assert "feat" in stats.commits[0].summary or "chore" in stats.commits[0].summary
    trailered = [c for c in stats.commits if c.trailers]
    assert trailered
    assert any(t.key == "Constraint" for t in trailered[0].trailers)


def test_init_and_overview(tmp_path: Path) -> None:
    repo = _init_mini_repo(tmp_path)
    result = init_repo(repo)
    assert result.commits_indexed == 2
    assert result.head
    ov = overview(repo)
    assert ov.metrics["total_commits"] == 2
    assert ov.metrics["total_authors"] >= 1
    assert ov.head == result.head


def test_update_incremental(tmp_path: Path) -> None:
    repo = _init_mini_repo(tmp_path)
    init_repo(repo)
    (repo / "src" / "main.py").write_text("print('hi2')\n", encoding="utf-8")
    _git(repo, "add", "src/main.py")
    _git(repo, "commit", "-m", "fix: bump")
    result = update_repo(repo)
    assert result.commits_indexed == 1
    with Store(repo) as store:
        assert store.commit_count() == 3


def test_change_type_modify_not_add(tmp_path: Path) -> None:
    repo = _init_mini_repo(tmp_path)
    stats = extract_commits(repo)
    # second commit only adds file → A; first is add README
    by_summary = {c.summary: c for c in stats.commits}
    feat = [c for c in stats.commits if c.summary.startswith("feat")][0]
    assert any(f.path.endswith("main.py") and f.change_type == "A" for f in feat.files)
    # modify existing
    (repo / "src" / "main.py").write_text("print('hi')\nprint(2)\n", encoding="utf-8")
    _git(repo, "add", "src/main.py")
    _git(repo, "commit", "-m", "fix: append only")
    stats2 = extract_commits(repo)
    fix = [c for c in stats2.commits if c.summary.startswith("fix")][0]
    main = [f for f in fix.files if f.path.endswith("main.py")][0]
    assert main.change_type == "M"
    assert main.additions >= 1


def test_overview_no_side_effect(tmp_path: Path) -> None:
    repo = _init_mini_repo(tmp_path)
    from repo_chronicle.config import chronicle_dir
    from repo_chronicle.pipeline import overview
    import pytest

    with pytest.raises(FileNotFoundError):
        overview(repo)
    assert not chronicle_dir(repo).exists()
