from __future__ import annotations

import subprocess
from pathlib import Path

from repo_chronicle.git.inspect import (
    cochange_graph,
    file_diff,
    files_for_commits,
    hierarchy_from_files,
)


def _git(repo: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(repo), *args],
        text=True,
    ).strip()


def _mini(repo: Path) -> str:
    repo.mkdir(parents=True)
    _git(repo, "init")
    _git(repo, "config", "user.email", "dev@example.com")
    _git(repo, "config", "user.name", "Dev")
    (repo / "pkg").mkdir()
    (repo / "pkg" / "a.py").write_text("a=1\n", encoding="utf-8")
    (repo / "pkg" / "b.py").write_text("b=1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "init")
    (repo / "pkg" / "a.py").write_text("a=2\n", encoding="utf-8")
    (repo / "pkg" / "b.py").write_text("b=2\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "change both")
    return _git(repo, "rev-parse", "HEAD")


def test_files_cochange_diff_hierarchy(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    sha = _mini(repo)
    files = files_for_commits(repo, [sha])
    assert len(files) == 2
    by = {f["path"]: f for f in files}
    assert by["pkg/a.py"]["additions"] >= 1
    assert by["pkg/a.py"]["change_type"] == "M"

    graph = cochange_graph(repo, [sha])
    assert len(graph["nodes"]) == 2
    assert len(graph["edges"]) == 1
    assert graph["edges"][0]["weight"] == 1

    d = file_diff(repo, sha, "pkg/a.py")
    assert "a=2" in d["diff"] or "+a=2" in d["diff"]
    assert d["additions"] >= 1

    tree = hierarchy_from_files(files)
    assert tree["name"] == "root"
    assert tree["children"]
    assert tree["children"][0]["name"] == "pkg"
