"""Lore-style commit message assist — dry-run by default."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path


def _run(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "git failed")
    return proc.stdout


def build_lore_message(
    repo: Path,
    *,
    summary: str | None = None,
    body: str | None = None,
    constraints: list[str] | None = None,
    rejected: list[str] | None = None,
    directives: list[str] | None = None,
    confidence: str = "medium",
) -> dict:
    """Compose a commit message with Lore trailers from staged diff hints."""
    staged = _run(repo, "diff", "--cached", "--stat")
    if not staged.strip():
        # fall back to unstaged for suggestion only
        staged = _run(repo, "diff", "--stat")
    name_status = _run(repo, "diff", "--cached", "--name-status") or _run(
        repo, "diff", "--name-status"
    )
    paths = []
    for line in name_status.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            paths.append(parts[-1])

    if not summary:
        if paths:
            top = paths[0].split("/")[0]
            summary = f"chore({top}): update {len(paths)} path(s)"
        else:
            summary = "chore: update"

    # strip accidental trailers from body
    body = (body or "").strip()
    trailers: dict[str, list[str]] = {
        "Constraint": list(constraints or []),
        "Rejected": list(rejected or []),
        "Directive": list(directives or []),
    }
    if confidence:
        trailers["Confidence"] = [confidence]

    lines = [summary, ""]
    if body:
        lines.append(body)
        lines.append("")
    elif staged.strip():
        lines.append("Staged changes:")
        for ln in staged.strip().splitlines()[:12]:
            lines.append(ln)
        lines.append("")

    for key, vals in trailers.items():
        for v in vals:
            if v.strip():
                lines.append(f"{key}: {v.strip()}")

    message = "\n".join(lines).rstrip() + "\n"
    flat = {k: v for k, v in trailers.items() if v}
    return {
        "dry_run": True,
        "message": message,
        "trailers": flat,
        "paths": paths[:50],
    }


def write_commit(repo: Path, message: str) -> str:
    """Create a git commit with the given message. Returns new HEAD sha."""
    proc = subprocess.run(
        ["git", "-C", str(repo), "commit", "-m", message],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "commit failed")
    head = _run(repo, "rev-parse", "HEAD").strip()
    return head
