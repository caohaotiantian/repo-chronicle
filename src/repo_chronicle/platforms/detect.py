"""Detect hosting platform from git remotes."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from repo_chronicle.platforms.base import CanonicalRepoRef

_HOST_MAP = (
    (re.compile(r"github\.com", re.I), "github"),
    (re.compile(r"gitcode\.com", re.I), "gitcode"),
    (re.compile(r"gitcode\.net", re.I), "gitcode"),
    # AtomGit is a common mirror host for CN ecosystems; treat as gitcode family
    (re.compile(r"atomgit\.com", re.I), "gitcode"),
)


def _run_git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return ""
    return proc.stdout.strip()


def parse_remote_url(url: str) -> CanonicalRepoRef | None:
    """Parse git remote URL into platform/owner/name."""
    url = url.strip()
    if not url:
        return None
    # git@host:owner/repo.git
    m = re.match(r"git@([^:]+):([^/]+)/([^/]+?)(?:\.git)?$", url)
    if not m:
        # https://host/owner/repo.git
        m = re.match(
            r"https?://([^/]+)/([^/]+)/([^/]+?)(?:\.git)?/?$",
            url,
        )
    if not m:
        # ssh://git@host/owner/repo.git
        m = re.match(
            r"ssh://git@([^/]+)/([^/]+)/([^/]+?)(?:\.git)?/?$",
            url,
        )
    if not m:
        return None
    host, owner, name = m.group(1), m.group(2), m.group(3)
    platform = None
    for rx, plat in _HOST_MAP:
        if rx.search(host):
            platform = plat
            break
    if not platform:
        return None
    return CanonicalRepoRef(
        platform=platform, owner=owner, name=name, remote_url=url
    )


def detect_repos(repo_path: Path) -> list[CanonicalRepoRef]:
    """Return unique CanonicalRepoRef for known platforms from remotes."""
    out: list[CanonicalRepoRef] = []
    seen: set[tuple[str, str, str]] = set()
    # origin first, then all
    remotes = _run_git(repo_path, "remote").splitlines()
    urls: list[str] = []
    for remote in remotes:
        remote = remote.strip()
        if not remote:
            continue
        url = _run_git(repo_path, "remote", "get-url", remote)
        if url:
            urls.append(url)
    for url in urls:
        ref = parse_remote_url(url)
        if not ref:
            continue
        key = (ref.platform, ref.owner, ref.name)
        if key in seen:
            continue
        seen.add(key)
        out.append(ref)
    return out
