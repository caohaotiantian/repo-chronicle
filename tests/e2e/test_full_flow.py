"""End-to-end: init → queries → export on a disposable git repo."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from repo_chronicle.export.bundle import export_report
from repo_chronicle.pipeline import init_repo
from repo_chronicle.query_api import (
    query_history,
    query_search,
    query_timeline,
    query_why,
)
from repo_chronicle.store.db import Store


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def _seed(repo: Path) -> None:
    repo.mkdir(parents=True)
    _git(repo, "init")
    _git(repo, "config", "user.email", "e2e@example.com")
    _git(repo, "config", "user.name", "E2E")
    (repo / "README.md").write_text("# e2e\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "chore: bootstrap")
    (repo / "src").mkdir()
    for i in range(9):
        (repo / "src" / f"m{i}.py").write_text(f"v={i}\n", encoding="utf-8")
    _git(repo, "add", "src")
    _git(
        repo,
        "commit",
        "-m",
        "feat: modules\n\nConstraint: flat layout\nRejected: monorepo | too early\n",
    )
    adr = repo / "docs" / "adr"
    adr.mkdir(parents=True)
    (adr / "0001-sqlite.md").write_text(
        "# SQLite\n\n## Context\nLocal first\n\n## Decision\nUse SQLite\n\n## Consequences\nSimple\n",
        encoding="utf-8",
    )
    _git(repo, "add", "docs")
    _git(repo, "commit", "-m", "docs: adr")


def test_full_agent_cli_surface(tmp_path: Path) -> None:
    repo = tmp_path / "app"
    _seed(repo)
    result = init_repo(repo)
    assert result.commits_indexed >= 3

    with Store(repo) as store:
        assert store.get_meta("analysis_version") == "1"
        assert store.commit_count() >= 3
        assert store.list_epochs()

    overview_metrics_ok = True
    with Store(repo) as store:
        from repo_chronicle.config import load_config

        ov = store.build_overview(load_config(repo))
        assert ov.metrics["total_commits"] >= 3
        assert ov.head

    tl = query_timeline(repo)
    assert tl["total"] >= 1
    why = query_why(repo, q="SQLite")
    assert why["total"] >= 1
    assert any(d["source_type"] == "adr" for d in why["decisions"])
    hist = query_history(repo, "src/m0.py")
    assert hist["total"] >= 1
    search = query_search(repo, "bootstrap")
    assert search["total"] >= 1

    out = tmp_path / "export"
    exp = export_report(repo, out)
    bundle = out / "chronicle.bundle.json"
    assert bundle.is_file()
    data = json.loads(bundle.read_text(encoding="utf-8"))
    assert data["version"] == 2
    assert "facts" in data and "narrative" in data
    assert "pull_requests" in data["facts"]
    assert (out / "animation" / "manifest.json").is_file()
    assert (out / "animation" / "frames.ndjson").is_file()
    assert exp["bundle"] == "chronicle.bundle.json"
    assert overview_metrics_ok
