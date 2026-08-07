from __future__ import annotations

import subprocess
from pathlib import Path

from repo_chronicle.lore.assist import build_lore_message


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def test_dry_run_lore_message(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "a@b.c")
    _git(repo, "config", "user.name", "A")
    (repo / "x.py").write_text("1\n", encoding="utf-8")
    _git(repo, "add", "x.py")
    data = build_lore_message(
        repo,
        constraints=["Keep simple"],
        rejected=["Rewrite all | too risky"],
        directives=["Do not drop tests"],
    )
    assert data["dry_run"] is True
    assert "Constraint: Keep simple" in data["message"]
    assert "Rejected:" in data["message"]
    assert "Directive:" in data["message"]
