from __future__ import annotations

import json
import subprocess
from pathlib import Path

from repo_chronicle.export.bundle import export_report
from repo_chronicle.pipeline import init_repo


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def test_export_bundle_and_animation(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "a@b.c")
    _git(repo, "config", "user.name", "A")
    (repo / "a.py").write_text("1\n", encoding="utf-8")
    _git(repo, "add", "a.py")
    _git(repo, "commit", "-m", "feat: a")
    (repo / "a.py").write_text("1\n2\n", encoding="utf-8")
    _git(repo, "add", "a.py")
    _git(repo, "commit", "-m", "fix: a")
    init_repo(repo)

    out = tmp_path / "out"
    result = export_report(repo, out, skip_narrative=False)
    bundle = out / "chronicle.bundle.json"
    assert bundle.is_file()
    data = json.loads(bundle.read_text(encoding="utf-8"))
    assert data["version"] == 1
    assert "facts" in data and "narrative" in data
    assert "metrics" in data["facts"]
    assert (out / "animation" / "manifest.json").is_file()
    frames = (out / "animation" / "frames.ndjson").read_text(encoding="utf-8").strip()
    assert frames
    assert result["bundle"] == "chronicle.bundle.json"
