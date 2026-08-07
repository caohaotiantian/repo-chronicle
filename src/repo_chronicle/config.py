"""Load and write .repo-chronicle.toml configuration."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib  # type: ignore

import tomli_w

CHRONICLE_DIR = ".repo-chronicle"
CONFIG_NAME = ".repo-chronicle.toml"
DB_NAME = "index.db"
SCHEMA_VERSION = 1

DEFAULT_CONFIG: dict[str, Any] = {
    "schema_version": SCHEMA_VERSION,
    "git": {
        # None = no hard cap. auto_sample_threshold triggers denser animation sampling.
        # "max_commits": 50000,
        "auto_sample_threshold": 20000,
        "sample_every_n_commits": 1,
    },
    "platforms": {
        "enabled": True,
        "github": {"enabled": True, "token_env": "GITHUB_TOKEN"},
        "gitcode": {"enabled": True, "token_env": "GITCODE_TOKEN"},
    },
    "narrative": {
        "enabled": True,
        "locale": "zh-CN",
        "provider": "openai_compatible",
        "api_key_env": "REPO_CHRONICLE_LLM_API_KEY",
    },
    "analysis": {
        "epoch_gap_days": 45,
        "min_event_files": 8,
    },
    "animation": {
        "max_paths": 2000,
        "sample_every_n_commits": 1,
        "max_keyframes": 5000,
    },
    "report": {"port": 8787},
}


def chronicle_dir(repo_path: Path) -> Path:
    return repo_path / CHRONICLE_DIR


def db_path(repo_path: Path) -> Path:
    return chronicle_dir(repo_path) / DB_NAME


def config_path(repo_path: Path) -> Path:
    """Prefer project-root config; fall back to runtime dir."""
    root = repo_path / CONFIG_NAME
    if root.is_file():
        return root
    return chronicle_dir(repo_path) / "config.toml"


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in override.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(repo_path: Path) -> dict[str, Any]:
    path = config_path(repo_path)
    if not path.is_file():
        return deep_merge(DEFAULT_CONFIG, {})
    with path.open("rb") as f:
        data = tomllib.load(f)
    return deep_merge(DEFAULT_CONFIG, data)


def write_default_config(repo_path: Path) -> Path:
    """Write example config at repo root if missing."""
    path = repo_path / CONFIG_NAME
    if path.is_file():
        return path
    path.write_text(
        tomli_w.dumps(DEFAULT_CONFIG),
        encoding="utf-8",
    )
    return path


def ensure_chronicle_dir(repo_path: Path) -> Path:
    d = chronicle_dir(repo_path)
    d.mkdir(parents=True, exist_ok=True)
    (d / "cache" / "narrative").mkdir(parents=True, exist_ok=True)
    return d
