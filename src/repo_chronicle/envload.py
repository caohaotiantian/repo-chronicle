"""Load .env files into process environment (without overwriting existing vars)."""

from __future__ import annotations

import os
from pathlib import Path


def _parse_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return out
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip()
        if (val.startswith('"') and val.endswith('"')) or (
            val.startswith("'") and val.endswith("'")
        ):
            val = val[1:-1]
        if key:
            out[key] = val
    return out


def load_dotenv(
    *candidates: Path | str | None,
    override: bool = False,
) -> list[str]:
    """Load first existing .env-style files. Returns list of loaded paths."""
    loaded: list[str] = []
    seen: set[Path] = set()
    for c in candidates:
        if not c:
            continue
        p = Path(c).expanduser().resolve()
        if p in seen or not p.is_file():
            continue
        seen.add(p)
        data = _parse_env_file(p)
        for k, v in data.items():
            if override or k not in os.environ:
                os.environ[k] = v
        loaded.append(str(p))
    return loaded


def load_project_env(repo_path: Path | None = None) -> list[str]:
    """Search common locations: repo root, cwd, package project root."""
    paths: list[Path | None] = []
    if repo_path is not None:
        paths.append(Path(repo_path) / ".env")
    paths.append(Path.cwd() / ".env")
    # repo-chronicle source tree (when developing)
    pkg_root = Path(__file__).resolve().parents[2]
    paths.append(pkg_root / ".env")
    return load_dotenv(*paths, override=False)
