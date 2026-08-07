from __future__ import annotations

import subprocess
from pathlib import Path

from repo_chronicle.narrative.composer import compose_narrative
from repo_chronicle.narrative.templates import rule_based_text, facts_pack_for_slot
from repo_chronicle.pipeline import init_repo
from repo_chronicle.config import load_config
from repo_chronicle.store.db import Store


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def test_rule_narrative_offline(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "a@b.c")
    _git(repo, "config", "user.name", "A")
    (repo / "f.txt").write_text("x\n", encoding="utf-8")
    _git(repo, "add", "f.txt")
    _git(repo, "commit", "-m", "feat: start\n\nConstraint: demo\n")
    init_repo(repo)
    cfg = load_config(repo)
    cfg["narrative"] = {
        "enabled": True,
        "locale": "zh-CN",
        "provider": "none",
    }
    with Store(repo) as store:
        result = compose_narrative(repo, store, cfg)
    assert result["provider"] == "none"
    assert any(b["slot"] == "repo_abstract" for b in result["blocks"])
    assert all(b["text"] for b in result["blocks"])


def test_rule_based_text_uses_facts() -> None:
    pack = facts_pack_for_slot(
        "repo_abstract",
        {
            "metrics": {"total_commits": 3, "total_authors": 1, "total_files_touched": 2},
            "epochs": [{"id": "epoch-0"}],
            "events": [],
            "decisions": [],
        },
        None,
    )
    text = rule_based_text("repo_abstract", pack, locale="zh-CN")
    assert "3" in text
