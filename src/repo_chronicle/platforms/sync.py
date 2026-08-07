"""Sync platform data into the store."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from repo_chronicle.platforms.base import CanonicalIssue, CanonicalPullRequest
from repo_chronicle.platforms.gitcode import GitCodeProvider
from repo_chronicle.platforms.github import GitHubProvider
from repo_chronicle.store.db import Store


def _ts(dt: datetime | None) -> int | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp())


def upsert_pull_requests(store: Store, prs: list[CanonicalPullRequest]) -> int:
    n = 0
    for pr in prs:
        store._conn.execute(
            """
            INSERT INTO pull_requests(
              id, platform, number, title, body, state, draft, author_login,
              base_ref, head_ref, created_at, merged_at, url, raw_json
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
              title=excluded.title,
              body=excluded.body,
              state=excluded.state,
              draft=excluded.draft,
              author_login=excluded.author_login,
              base_ref=excluded.base_ref,
              head_ref=excluded.head_ref,
              merged_at=excluded.merged_at,
              url=excluded.url
            """,
            (
                pr.id,
                pr.platform,
                pr.number,
                pr.title,
                pr.body,
                pr.state,
                1 if pr.draft else 0,
                pr.author,
                pr.base_ref,
                pr.head_ref,
                None,
                _ts(pr.merged_at),
                pr.url,
                None,
            ),
        )
        store._conn.execute("DELETE FROM pr_reviews WHERE pr_id=?", (pr.id,))
        store._conn.execute("DELETE FROM pr_commit_links WHERE pr_id=?", (pr.id,))
        for rev in pr.reviews:
            store._conn.execute(
                """
                INSERT INTO pr_reviews(id, pr_id, author_login, state, body, submitted_at)
                VALUES(?,?,?,?,?,?)
                """,
                (
                    rev.id,
                    pr.id,
                    rev.author,
                    rev.state,
                    rev.body,
                    _ts(rev.submitted_at),
                ),
            )
        for sha in pr.linked_commit_shas:
            store._conn.execute(
                "INSERT OR IGNORE INTO pr_commit_links(pr_id, sha) VALUES(?,?)",
                (pr.id, sha),
            )
        n += 1
    store._conn.commit()
    return n


def upsert_issues(store: Store, issues: list[CanonicalIssue]) -> int:
    n = 0
    for issue in issues:
        store._conn.execute(
            """
            INSERT INTO issues(
              id, platform, number, title, body, state, labels_json,
              author_login, created_at, closed_at, url, raw_json
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
              title=excluded.title,
              body=excluded.body,
              state=excluded.state,
              labels_json=excluded.labels_json,
              author_login=excluded.author_login,
              closed_at=excluded.closed_at,
              url=excluded.url
            """,
            (
                issue.id,
                issue.platform,
                issue.number,
                issue.title,
                issue.body,
                issue.state,
                json.dumps(issue.labels),
                issue.author,
                _ts(issue.created_at),
                _ts(issue.closed_at),
                issue.url,
                None,
            ),
        )
        n += 1
    store._conn.commit()
    return n


def sync_platforms(
    repo_path: Path,
    store: Store,
    config: dict[str, Any],
    *,
    require: bool = False,
) -> tuple[int, int, list[str]]:
    """Returns (prs, issues, warnings)."""
    warnings: list[str] = []
    prs_n = 0
    issues_n = 0
    platforms = config.get("platforms", {})
    if not platforms.get("enabled", True):
        return 0, 0, ["platforms_disabled"]

    providers: list[Any] = []
    gh_cfg = platforms.get("github", {})
    gc_cfg = platforms.get("gitcode", {})
    if gh_cfg.get("enabled", True):
        providers.append(
            GitHubProvider(
                token_env=gh_cfg.get("token_env", "GITHUB_TOKEN"),
                max_items=int(gh_cfg.get("max_items", 50)),
                fetch_details=gh_cfg.get("fetch_details"),
            )
        )
    if gc_cfg.get("enabled", True):
        providers.append(
            GitCodeProvider(
                token_env=gc_cfg.get("token_env", "GITCODE_TOKEN"),
                base_url=gc_cfg.get("base_url", "https://api.gitcode.com/api/v5"),
            )
        )

    try:
        for provider in providers:
            ref = provider.detect(repo_path)
            if ref is None:
                continue
            token = getattr(provider, "token", None)
            # GitHub public API works without token; GitCode still needs token.
            if provider.name == "gitcode" and not token:
                warnings.append(f"{provider.name}_token_missing_skip")
                if require:
                    raise RuntimeError(f"{provider.name} token required")
                continue
            if provider.name == "github" and not token:
                warnings.append("github_public_unauthenticated")
            try:
                prs = provider.list_pull_requests(ref)
                issues = provider.list_issues(ref)
                prs_n += upsert_pull_requests(store, prs)
                issues_n += upsert_issues(store, issues)
                store.set_meta(
                    f"platform:{provider.name}:last_sync_at",
                    datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                )
                store._conn.execute(
                    """
                    INSERT INTO platform_repos(platform, owner, name, remote_url)
                    VALUES(?,?,?,?)
                    ON CONFLICT(platform, owner, name) DO UPDATE SET remote_url=excluded.remote_url
                    """,
                    (ref.platform, ref.owner, ref.name, ref.remote_url),
                )
                store._conn.commit()
                if not prs and not issues and provider.name == "github" and not token:
                    warnings.append("github_public_empty_or_rate_limited")
            except Exception as e:  # noqa: BLE001 — surface as warning
                warnings.append(f"{provider.name}_sync_error:{e}")
                if require:
                    raise
    finally:
        for provider in providers:
            close = getattr(provider, "close", None)
            if close:
                close()

    return prs_n, issues_n, warnings
