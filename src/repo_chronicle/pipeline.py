"""Index pipeline: git extract → store (+ platform sync)."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path

from repo_chronicle.config import (
    db_path,
    ensure_chronicle_dir,
    load_config,
    write_default_config,
)
from repo_chronicle.envload import load_project_env
from repo_chronicle.git.extractor import (
    GitError,
    assert_git_repo,
    estimate_commit_count,
    extract_commits,
    is_ancestor,
    rev_parse_head,
)
from repo_chronicle.git.scale import plan_scale
from repo_chronicle.models import IndexResult
from repo_chronicle.analyze.pipeline import run_analysis
from repo_chronicle.narrative.composer import compose_narrative
from repo_chronicle.platforms.sync import sync_platforms
from repo_chronicle.store.db import Store


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def init_repo(
    repo_path: Path, *, rebuild: bool = False, require_platforms: bool = False
) -> IndexResult:
    repo_path = repo_path.resolve()
    load_project_env(repo_path)
    t0 = time.perf_counter()
    assert_git_repo(repo_path)
    ensure_chronicle_dir(repo_path)
    write_default_config(repo_path)
    warnings: list[str] = []
    action = "rebuild" if rebuild else "init"

    with Store(repo_path) as store:
        try:
            cfg = load_config(repo_path)
            estimate = estimate_commit_count(repo_path)
            scale = plan_scale(estimate, cfg)
            if scale.mode != "full":
                warnings.append(
                    f"scale_mode={scale.mode};max_commits={scale.max_commits};"
                    f"sample_every={scale.sample_every_n_commits}"
                )
            # Persist scale into effective config for animation export
            cfg = {
                **cfg,
                "animation": {
                    **cfg.get("animation", {}),
                    "sample_every_n_commits": scale.sample_every_n_commits,
                    "max_paths": scale.max_paths,
                    "max_keyframes": scale.max_keyframes,
                },
            }
            stats = extract_commits(repo_path, max_count=scale.max_commits)
            n = store.replace_all_commits(stats.commits, stats.head)
            store.set_meta("scale_mode", scale.mode)
            store.set_meta("commit_estimate", str(estimate))
            prs_n, issues_n, pw = sync_platforms(
                repo_path, store, cfg, require=require_platforms
            )
            warnings.extend(pw)
            try:
                run_analysis(repo_path, store, cfg)
            except Exception as e:  # noqa: BLE001
                warnings.append(f"analysis_error:{e}")
            try:
                nr = compose_narrative(repo_path, store, cfg)
                warnings.extend(nr.get("warnings") or [])
            except Exception as e:  # noqa: BLE001
                warnings.append(f"narrative_error:{e}")
            duration = int((time.perf_counter() - t0) * 1000)
            return IndexResult(
                action=action,
                commits_indexed=n,
                prs_indexed=prs_n,
                issues_indexed=issues_n,
                head=stats.head,
                duration_ms=duration,
                warnings=warnings,
            )
        except GitError:
            raise


def update_repo(
    repo_path: Path, *, require_platforms: bool = False
) -> IndexResult:
    repo_path = repo_path.resolve()
    t0 = time.perf_counter()
    assert_git_repo(repo_path)
    if not db_path(repo_path).is_file():
        return init_repo(repo_path, require_platforms=require_platforms)

    warnings: list[str] = []
    with Store(repo_path) as store:
        if store.commit_count() == 0:
            # incomplete index
            store.close()
            return init_repo(repo_path, require_platforms=require_platforms)

        since = store.get_meta("head_sha")
        try:
            head = rev_parse_head(repo_path)
            commits_n = 0
            need_analysis = False
            cfg = load_config(repo_path)
            scale = plan_scale(estimate_commit_count(repo_path), cfg)
            if since and not is_ancestor(repo_path, since, "HEAD"):
                # history rewrite — full replace
                stats = extract_commits(repo_path, max_count=scale.max_commits)
                commits_n = store.replace_all_commits(stats.commits, stats.head)
                head = stats.head
                warnings.append("history_rewritten_full_reindex")
                need_analysis = True
            elif since and head == since:
                pass
            else:
                stats = extract_commits(repo_path, since_sha=since)
                commits_n = store.upsert_commits(stats.commits)
                store.set_meta("head_sha", stats.head)
                store.set_meta("last_full_index_at", _now_iso())
                head = stats.head
                need_analysis = commits_n > 0

            prs_n, issues_n, pw = sync_platforms(
                repo_path, store, cfg, require=require_platforms
            )
            warnings.extend(pw)
            if need_analysis or prs_n or issues_n or store.get_meta("analysis_version") is None:
                try:
                    run_analysis(repo_path, store, cfg)
                except Exception as e:  # noqa: BLE001
                    warnings.append(f"analysis_error:{e}")
                try:
                    nr = compose_narrative(repo_path, store, cfg)
                    warnings.extend(nr.get("warnings") or [])
                except Exception as e:  # noqa: BLE001
                    warnings.append(f"narrative_error:{e}")
            if commits_n == 0 and not prs_n and not issues_n:
                warnings.append("already_up_to_date")
            duration = int((time.perf_counter() - t0) * 1000)
            return IndexResult(
                action="update",
                commits_indexed=commits_n,
                prs_indexed=prs_n,
                issues_indexed=issues_n,
                head=head,
                duration_ms=duration,
                warnings=warnings,
            )
        except GitError:
            raise


def overview(repo_path: Path):
    repo_path = repo_path.resolve()
    if not db_path(repo_path).is_file():
        raise FileNotFoundError("not initialized; run repo-chronicle init")
    cfg = load_config(repo_path)
    with Store(repo_path, create=False) as store:
        if store.commit_count() == 0 and not store.get_meta("head_sha"):
            raise FileNotFoundError("not initialized; run repo-chronicle init")
        return store.build_overview(cfg)
