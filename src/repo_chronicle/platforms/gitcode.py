"""GitCode API provider (GitHub-like REST; base_url configurable)."""

from __future__ import annotations

import os
from datetime import datetime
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


class GitCodeProvider:
    """Maps GitCode REST payloads into Canonical models.

    Base URL and auth are configurable because public API details vary.
    Default assumptions: docs/contracts/platforms.md.
    """

    name = "gitcode"

    def __init__(
        self,
        *,
        token: str | None = None,
        token_env: str = "GITCODE_TOKEN",
        base_url: str = "https://api.gitcode.com/api/v5",
        auth_header: str = "Authorization",
        auth_prefix: str = "Bearer ",
        client: httpx.Client | None = None,
    ) -> None:
        self.token = token or os.environ.get(token_env)
        self.base_url = base_url.rstrip("/")
        self.auth_header = auth_header
        self.auth_prefix = auth_prefix
        self._client = client
        self._owns_client = client is None

    def _get_client(self) -> httpx.Client:
        if self._client is not None:
            return self._client
        headers: dict[str, str] = {"Accept": "application/json"}
        if self.token:
            headers[self.auth_header] = f"{self.auth_prefix}{self.token}"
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
            if ref.platform == "gitcode":
                return ref
        return None

    def _paginate(self, path: str, params: dict[str, Any] | None = None) -> list[dict]:
        client = self._get_client()
        params = dict(params or {})
        params.setdefault("per_page", 100)
        page = 1
        items: list[dict] = []
        while True:
            params["page"] = page
            resp = client.get(path, params=params)
            if resp.status_code in (401, 403, 404):
                return items
            resp.raise_for_status()
            batch = resp.json()
            # some APIs wrap list
            if isinstance(batch, dict):
                batch = batch.get("data") or batch.get("list") or []
            if not isinstance(batch, list) or not batch:
                break
            items.extend(batch)
            if len(batch) < int(params.get("per_page", 100)):
                break
            page += 1
            if page > 100:
                break
        return items

    def list_pull_requests(
        self, ref: CanonicalRepoRef, since: datetime | None = None
    ) -> list[CanonicalPullRequest]:
        if not self.token:
            return []
        # Gitee/GitCode-style path; may need project id — path form used first
        path = f"/repos/{ref.owner}/{ref.name}/pulls"
        raw = self._paginate(path, {"state": "all"})
        out: list[CanonicalPullRequest] = []
        for pr in raw:
            number = int(pr.get("number") or pr.get("id") or 0)
            if not number:
                continue
            updated = _parse_dt(pr.get("updated_at"))
            if since and updated and updated < since:
                continue
            user = pr.get("user") or pr.get("author") or {}
            if isinstance(user, str):
                login = user
            else:
                login = user.get("login") or user.get("username")
            out.append(
                CanonicalPullRequest(
                    id=f"gitcode:pr:{number}",
                    number=number,
                    title=pr.get("title") or "",
                    body=pr.get("body") or pr.get("description") or "",
                    state=pr.get("state") or "open",
                    draft=bool(pr.get("draft")),
                    author=login,
                    base_ref=(pr.get("base") or {}).get("ref")
                    if isinstance(pr.get("base"), dict)
                    else pr.get("base"),
                    head_ref=(pr.get("head") or {}).get("ref")
                    if isinstance(pr.get("head"), dict)
                    else pr.get("head"),
                    reviews=[],
                    merged_at=_parse_dt(pr.get("merged_at")),
                    url=pr.get("html_url") or pr.get("url"),
                    platform="gitcode",
                    linked_commit_shas=[],
                )
            )
        return out

    def list_issues(
        self, ref: CanonicalRepoRef, since: datetime | None = None
    ) -> list[CanonicalIssue]:
        if not self.token:
            return []
        path = f"/repos/{ref.owner}/{ref.name}/issues"
        raw = self._paginate(path, {"state": "all"})
        out: list[CanonicalIssue] = []
        for issue in raw:
            if issue.get("pull_request") or issue.get("is_pull"):
                continue
            number = int(issue.get("number") or issue.get("id") or 0)
            if not number:
                continue
            updated = _parse_dt(issue.get("updated_at"))
            if since and updated and updated < since:
                continue
            user = issue.get("user") or issue.get("author") or {}
            login = user if isinstance(user, str) else (
                user.get("login") or user.get("username")
            )
            labels_raw = issue.get("labels") or []
            labels: list[str] = []
            for lab in labels_raw:
                if isinstance(lab, dict):
                    labels.append(lab.get("name") or "")
                else:
                    labels.append(str(lab))
            out.append(
                CanonicalIssue(
                    id=f"gitcode:{number}",
                    number=number,
                    title=issue.get("title") or "",
                    body=issue.get("body") or issue.get("description") or "",
                    state=issue.get("state") or "open",
                    labels=[x for x in labels if x],
                    author=login,
                    created_at=_parse_dt(issue.get("created_at")),
                    closed_at=_parse_dt(issue.get("closed_at")),
                    url=issue.get("html_url") or issue.get("url"),
                    platform="gitcode",
                )
            )
        return out
