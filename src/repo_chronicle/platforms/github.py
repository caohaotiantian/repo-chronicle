"""GitHub REST API provider."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from repo_chronicle.platforms.base import (
    CanonicalIssue,
    CanonicalPullRequest,
    CanonicalRepoRef,
    CanonicalReview,
)
from repo_chronicle.platforms.detect import detect_repos


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


class GitHubProvider:
    name = "github"

    def __init__(
        self,
        *,
        token: str | None = None,
        token_env: str = "GITHUB_TOKEN",
        base_url: str = "https://api.github.com",
        client: httpx.Client | None = None,
        max_items: int = 50,
        fetch_details: bool | None = None,
    ) -> None:
        self.token = token or os.environ.get(token_env) or os.environ.get("GH_TOKEN")
        self.base_url = base_url.rstrip("/")
        self._client = client
        self._owns_client = client is None
        # Public unauthenticated API works for public repos (low rate limit).
        self.max_items = max_items
        # Reviews/commits N+1: only with token by default
        self.fetch_details = (
            bool(self.token) if fetch_details is None else fetch_details
        )

    def _get_client(self) -> httpx.Client:
        if self._client is not None:
            return self._client
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        self._client = httpx.Client(
            base_url=self.base_url, headers=headers, timeout=60.0
        )
        return self._client

    def close(self) -> None:
        if self._owns_client and self._client is not None:
            self._client.close()
            self._client = None

    def detect(self, repo_path: Path) -> CanonicalRepoRef | None:
        for ref in detect_repos(repo_path):
            if ref.platform == "github":
                return ref
        return None

    def _paginate(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        max_items: int | None = None,
    ) -> list[dict]:
        client = self._get_client()
        params = dict(params or {})
        params.setdefault("per_page", min(100, max_items or 100))
        page = 1
        items: list[dict] = []
        limit = max_items if max_items is not None else 10_000
        while True:
            params["page"] = page
            resp = client.get(path, params=params)
            if resp.status_code == 404:
                return items
            if resp.status_code == 403 and not self.token:
                # rate limit / forbidden without token
                break
            resp.raise_for_status()
            batch = resp.json()
            if not isinstance(batch, list):
                break
            items.extend(batch)
            if len(items) >= limit:
                return items[:limit]
            link = resp.headers.get("Link", "")
            if 'rel="next"' not in link:
                break
            page += 1
            if page > 100:
                break
        return items

    def list_pull_requests(
        self, ref: CanonicalRepoRef, since: datetime | None = None
    ) -> list[CanonicalPullRequest]:
        # Public repos work without token; private need token.
        path = f"/repos/{ref.owner}/{ref.name}/pulls"
        raw = self._paginate(
            path,
            {"state": "all", "sort": "updated", "direction": "desc"},
            max_items=self.max_items,
        )
        out: list[CanonicalPullRequest] = []
        for pr in raw:
            updated = _parse_dt(pr.get("updated_at"))
            if since and updated and updated < since:
                continue
            number = int(pr["number"])
            pr_id = f"github:pr:{number}"
            reviews: list[CanonicalReview] = []
            commits: list[str] = []
            if self.fetch_details:
                reviews = self._list_reviews(ref, number)
                commits = self._list_pr_commits(ref, number)
            # merge commit sha if present on list payload
            if pr.get("merge_commit_sha"):
                commits = list(dict.fromkeys([*commits, pr["merge_commit_sha"]]))
            out.append(
                CanonicalPullRequest(
                    id=pr_id,
                    number=number,
                    title=pr.get("title") or "",
                    body=pr.get("body") or "",
                    state=pr.get("state") or "open",
                    draft=bool(pr.get("draft")),
                    author=(pr.get("user") or {}).get("login"),
                    base_ref=(pr.get("base") or {}).get("ref"),
                    head_ref=(pr.get("head") or {}).get("ref"),
                    reviews=reviews,
                    merged_at=_parse_dt(pr.get("merged_at")),
                    url=pr.get("html_url"),
                    platform="github",
                    linked_commit_shas=commits,
                )
            )
        return out

    def _list_reviews(
        self, ref: CanonicalRepoRef, number: int
    ) -> list[CanonicalReview]:
        path = f"/repos/{ref.owner}/{ref.name}/pulls/{number}/reviews"
        raw = self._paginate(path)
        reviews: list[CanonicalReview] = []
        for r in raw:
            rid = r.get("id")
            reviews.append(
                CanonicalReview(
                    id=f"github:pr:{number}:review:{rid}",
                    author=(r.get("user") or {}).get("login"),
                    state=r.get("state") or "",
                    body=r.get("body") or "",
                    submitted_at=_parse_dt(r.get("submitted_at")),
                )
            )
        return reviews

    def _list_pr_commits(self, ref: CanonicalRepoRef, number: int) -> list[str]:
        path = f"/repos/{ref.owner}/{ref.name}/pulls/{number}/commits"
        raw = self._paginate(path)
        return [c.get("sha", "") for c in raw if c.get("sha")]

    def list_issues(
        self, ref: CanonicalRepoRef, since: datetime | None = None
    ) -> list[CanonicalIssue]:
        """List issues only (GitHub /issues also returns PRs — skip those)."""
        path = f"/repos/{ref.owner}/{ref.name}/issues"
        # Over-fetch because many rows may be PRs
        raw = self._paginate(
            path,
            {"state": "all", "sort": "updated", "direction": "desc"},
            max_items=max(self.max_items * 3, self.max_items),
        )
        out: list[CanonicalIssue] = []
        for issue in raw:
            if "pull_request" in issue:
                continue
            updated = _parse_dt(issue.get("updated_at"))
            if since and updated and updated < since:
                continue
            number = int(issue["number"])
            labels = []
            for lab in issue.get("labels") or []:
                if isinstance(lab, dict):
                    labels.append(lab.get("name") or "")
                else:
                    labels.append(str(lab))
            out.append(
                CanonicalIssue(
                    id=f"github:{number}",
                    number=number,
                    title=issue.get("title") or "",
                    body=issue.get("body") or "",
                    state=issue.get("state") or "open",
                    labels=[x for x in labels if x],
                    author=(issue.get("user") or {}).get("login"),
                    created_at=_parse_dt(issue.get("created_at")),
                    closed_at=_parse_dt(issue.get("closed_at")),
                    url=issue.get("html_url"),
                    platform="github",
                )
            )
            if len(out) >= self.max_items:
                break
        return out
