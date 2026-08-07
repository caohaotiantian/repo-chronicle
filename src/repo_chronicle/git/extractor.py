"""Extract commits and file changes from a local git repository."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from repo_chronicle.models import CommitRecord, FileChange, Trailer

_RS = "\x1e"
_FS = "\x1f"

_LOG_FORMAT = _FS.join(
    [
        "%H",
        "%P",
        "%an",
        "%ae",
        "%aI",
        "%s",
        "%b",
    ]
)


class GitError(RuntimeError):
    pass


def _run_git(repo: Path, *args: str) -> str:
    try:
        proc = subprocess.run(
            # core.quotepath=false keeps UTF-8 paths unquoted (no C-style escapes)
            ["git", "-C", str(repo), "-c", "core.quotepath=false", *args],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except FileNotFoundError as e:
        raise GitError("git executable not found") from e
    if proc.returncode != 0:
        raise GitError(proc.stderr.strip() or f"git {' '.join(args)} failed")
    return proc.stdout


def assert_git_repo(repo: Path) -> None:
    try:
        _run_git(repo, "rev-parse", "--is-inside-work-tree")
    except GitError as e:
        raise GitError(f"not a git repository: {repo}") from e


def rev_parse_head(repo: Path) -> str:
    return _run_git(repo, "rev-parse", "HEAD").strip()


def estimate_commit_count(repo: Path) -> int:
    """Fast count of commits reachable from HEAD."""
    out = _run_git(repo, "rev-list", "--count", "HEAD").strip()
    try:
        return int(out)
    except ValueError:
        return 0


def is_ancestor(repo: Path, maybe_ancestor: str, tip: str = "HEAD") -> bool:
    proc = subprocess.run(
        ["git", "-C", str(repo), "merge-base", "--is-ancestor", maybe_ancestor, tip],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return proc.returncode == 0


def parse_trailers(body: str) -> tuple[str, list[Trailer]]:
    """Parse git trailers after a blank line, or body entirely composed of trailers."""
    if not body.strip():
        return "", []
    lines = body.rstrip("\n").split("\n")
    trailer_re = re.compile(r"^([A-Za-z0-9][A-Za-z0-9-]*):\s*(.*)$")

    def try_block(block: list[str]) -> list[Trailer] | None:
        trailers: list[Trailer] = []
        for line in block:
            if not line.strip():
                continue
            m = trailer_re.match(line)
            if not m:
                return None
            trailers.append(Trailer(key=m.group(1), value=m.group(2)))
        return trailers or None

    # Case 1: blank line separates prose from trailer block at end
    blank_at = None
    for i in range(len(lines) - 1, -1, -1):
        if not lines[i].strip():
            blank_at = i
            break
    if blank_at is not None:
        trailers = try_block(lines[blank_at + 1 :])
        if trailers:
            clean = "\n".join(lines[:blank_at]).strip("\n")
            return clean, trailers

    # Case 2: entire body is trailers (subject already separated by git)
    trailers = try_block(lines)
    if trailers:
        return "", trailers

    return body.rstrip("\n"), []


def _parse_rename_path(status_path: str) -> tuple[str, str | None]:
    if "\t" in status_path:
        old_p, new_p = status_path.split("\t", 1)
        return new_p, old_p
    if " => " in status_path:
        m = re.match(r"^(.*)\{(.+) => (.+)\}(.*)$", status_path)
        if m:
            old_p = f"{m.group(1)}{m.group(2)}{m.group(4)}"
            new_p = f"{m.group(1)}{m.group(3)}{m.group(4)}"
            return new_p, old_p
        left, right = status_path.split(" => ", 1)
        return right, left
    return status_path, None


def _rev_range(since_sha: str | None) -> list[str]:
    if since_sha:
        return [f"{since_sha}..HEAD"]
    return ["HEAD"]


def _collect_name_status(
    repo: Path, since_sha: str | None, max_count: int | None
) -> dict[str, list[FileChange]]:
    """sha -> file changes from --name-status (types only; stats filled later)."""
    args = ["log", f"--format={_RS}%H", "--name-status", "-M"]
    if max_count is not None:
        args.append(f"-n{max_count}")
    args.extend(_rev_range(since_sha))
    raw = _run_git(repo, *args)
    out: dict[str, list[FileChange]] = {}
    for chunk in raw.split(_RS):
        chunk = chunk.strip("\n")
        if not chunk.strip():
            continue
        lines = chunk.splitlines()
        sha = lines[0].strip()
        files: list[FileChange] = []
        for line in lines[1:]:
            if not line.strip():
                continue
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            status = parts[0]
            code = status[0] if status else "M"
            if code in ("R", "C") and len(parts) >= 3:
                path, old_path, change_type = parts[2], parts[1], "R"
            elif code == "A":
                path, old_path, change_type = parts[1], None, "A"
            elif code == "D":
                path, old_path, change_type = parts[1], None, "D"
            else:
                path, old_path, change_type = parts[1], None, "M"
            files.append(
                FileChange(
                    path=path,
                    change_type=change_type,  # type: ignore[arg-type]
                    old_path=old_path,
                )
            )
        out[sha] = files
    return out


def _collect_numstat(
    repo: Path, since_sha: str | None, max_count: int | None
) -> dict[str, dict[str, tuple[int, int]]]:
    """sha -> path -> (add, del)."""
    args = ["log", f"--format={_RS}%H", "--numstat", "-M"]
    if max_count is not None:
        args.append(f"-n{max_count}")
    args.extend(_rev_range(since_sha))
    raw = _run_git(repo, *args)
    out: dict[str, dict[str, tuple[int, int]]] = {}
    for chunk in raw.split(_RS):
        chunk = chunk.strip("\n")
        if not chunk.strip():
            continue
        lines = chunk.splitlines()
        sha = lines[0].strip()
        stats: dict[str, tuple[int, int]] = {}
        for line in lines[1:]:
            if not line.strip():
                continue
            parts = line.split("\t")
            if len(parts) < 3:
                continue
            add_s, del_s = parts[0], parts[1]
            path_part = "\t".join(parts[2:])
            path, _ = _parse_rename_path(path_part)
            additions = 0 if add_s == "-" else int(add_s)
            deletions = 0 if del_s == "-" else int(del_s)
            stats[path] = (additions, deletions)
        out[sha] = stats
    return out


@dataclass
class ExtractStats:
    commits: list[CommitRecord]
    head: str


def extract_commits(
    repo: Path,
    *,
    since_sha: str | None = None,
    max_count: int | None = None,
) -> ExtractStats:
    """Extract commits (newest first). Uses separate name-status + numstat logs."""
    assert_git_repo(repo)
    head = rev_parse_head(repo)

    if since_sha:
        try:
            _run_git(repo, "rev-parse", "--verify", f"{since_sha}^{{commit}}")
        except GitError as e:
            raise GitError(f"invalid since_sha: {since_sha}") from e

    name_status = _collect_name_status(repo, since_sha, max_count)
    numstats = _collect_numstat(repo, since_sha, max_count)

    args = [
        "log",
        f"--format={_RS}%n{_LOG_FORMAT}",
        "--date=iso-strict",
    ]
    if max_count is not None:
        args.append(f"-n{max_count}")
    args.extend(_rev_range(since_sha))

    raw = _run_git(repo, *args)
    if not raw.strip():
        return ExtractStats(commits=[], head=head)

    records: list[CommitRecord] = []
    for chunk in raw.split(_RS):
        chunk = chunk.strip("\n")
        if not chunk.strip() or _FS not in chunk:
            continue
        parts = chunk.split(_FS, 6)
        if len(parts) < 7:
            continue
        sha, parents_s, an, ae, aI, subject, body = parts
        sha = sha.strip()
        parents = [p for p in parents_s.split() if p]
        clean_body, trailers = parse_trailers(body.strip("\n"))
        try:
            dt = datetime.fromisoformat(aI.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            authored_at = int(dt.timestamp())
        except ValueError:
            authored_at = 0

        files_base = name_status.get(sha, [])
        stats = numstats.get(sha, {})
        files: list[FileChange] = []
        for f in files_base:
            add, dele = stats.get(f.path, (0, 0))
            if f.old_path and (add, dele) == (0, 0):
                add, dele = stats.get(f.old_path, (0, 0))
            files.append(
                FileChange(
                    path=f.path,
                    change_type=f.change_type,
                    additions=add,
                    deletions=dele,
                    old_path=f.old_path,
                )
            )

        records.append(
            CommitRecord(
                sha=sha,
                author_name=an,
                author_email=ae,
                authored_at=authored_at,
                summary=subject.strip(),
                body=clean_body,
                parents=parents,
                is_merge=len(parents) > 1,
                files=files,
                trailers=trailers,
            )
        )

    return ExtractStats(commits=records, head=head)
