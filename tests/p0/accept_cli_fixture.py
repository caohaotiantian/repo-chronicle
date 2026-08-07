#!/usr/bin/env python3
"""P0 accept: init + overview JSON via installed console script."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def run(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def main() -> int:
    rc = shutil.which("repo-chronicle")
    # Prefer uv-run entry when available
    base = ["uv", "run", "repo-chronicle"] if shutil.which("uv") else (
        [rc] if rc else [sys.executable, "-m", "repo_chronicle.cli"]
    )

    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "fixture"
        repo.mkdir()
        for args in (
            ["git", "init"],
            ["git", "config", "user.email", "a@b.c"],
            ["git", "config", "user.name", "A"],
        ):
            r = run(args, cwd=repo)
            if r.returncode != 0:
                print(r.stderr, file=sys.stderr)
                return 1
        (repo / "f.txt").write_text("x\n", encoding="utf-8")
        run(["git", "add", "f.txt"], cwd=repo)
        r = run(["git", "commit", "-m", "init"], cwd=repo)
        if r.returncode != 0:
            print(r.stderr, file=sys.stderr)
            return 1

        r = run([*base, "init", "--path", str(repo), "--json"])
        if r.returncode != 0:
            print(r.stdout, r.stderr, file=sys.stderr)
            return 1
        init_payload = json.loads(r.stdout)
        assert init_payload["ok"] is True
        assert init_payload["cli_json_version"] == 1
        assert init_payload["data"]["commits_indexed"] >= 1

        r = run([*base, "query", "overview", "--path", str(repo), "--json"])
        if r.returncode != 0:
            print(r.stdout, r.stderr, file=sys.stderr)
            return 1
        ov = json.loads(r.stdout)
        assert ov["ok"] is True
        assert ov["command"] == "query.overview"
        assert ov["data"]["metrics"]["total_commits"] >= 1
        assert ov["data"]["head"]
        print("accept_cli_fixture: OK")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
