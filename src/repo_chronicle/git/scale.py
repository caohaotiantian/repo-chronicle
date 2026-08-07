"""Large-repo indexing strategies."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ScalePlan:
    """How to bound extract/analysis cost for large histories."""

    max_commits: int | None
    sample_every_n_commits: int
    max_paths: int
    max_keyframes: int
    mode: str  # full | sampled | capped


def plan_scale(
    commit_estimate: int | None,
    config: dict[str, Any],
) -> ScalePlan:
    """Derive scale plan from config + optional commit estimate.

    Config keys (optional):
      git.max_commits
      git.auto_sample_threshold (default 20000)
      git.sample_every_n_commits
      animation.max_paths / max_keyframes / sample_every_n_commits
    """
    git_cfg = config.get("git", {})
    anim = config.get("animation", {})
    max_commits = git_cfg.get("max_commits")
    if max_commits is not None:
        max_commits = int(max_commits)

    threshold = int(git_cfg.get("auto_sample_threshold", 20_000))
    sample_every = int(
        git_cfg.get("sample_every_n_commits")
        or anim.get("sample_every_n_commits")
        or 1
    )
    max_paths = int(anim.get("max_paths", 2000))
    max_keyframes = int(anim.get("max_keyframes", 5000))

    estimate = commit_estimate or 0
    if max_commits is not None:
        mode = "capped"
        sample_every = max(sample_every, 1)
    elif estimate >= threshold:
        mode = "sampled"
        # Aim for ~threshold commits worth of density
        sample_every = max(sample_every, max(1, estimate // threshold))
        max_commits = None
    else:
        mode = "full"
        sample_every = max(sample_every, 1)

    return ScalePlan(
        max_commits=max_commits,
        sample_every_n_commits=sample_every,
        max_paths=max_paths,
        max_keyframes=max_keyframes,
        mode=mode,
    )
