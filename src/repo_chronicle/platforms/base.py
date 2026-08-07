"""Git platform provider protocol — see docs/contracts/platforms.md."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Protocol


@dataclass
class CanonicalRepoRef:
    platform: str
    owner: str
    name: str
    remote_url: str | None = None


@dataclass
class CanonicalIssue:
    id: str
    number: int
    title: str
    body: str
    state: str
    labels: list[str] = field(default_factory=list)
    author: str | None = None
    created_at: datetime | None = None
    closed_at: datetime | None = None
    url: str | None = None
    platform: str = ""


@dataclass
class CanonicalReview:
    id: str
    author: str | None
    state: str
    body: str
    submitted_at: datetime | None = None


@dataclass
class CanonicalPullRequest:
    id: str
    number: int
    title: str
    body: str
    state: str
    draft: bool = False
    author: str | None = None
    base_ref: str | None = None
    head_ref: str | None = None
    reviews: list[CanonicalReview] = field(default_factory=list)
    merged_at: datetime | None = None
    url: str | None = None
    platform: str = ""
    linked_commit_shas: list[str] = field(default_factory=list)


class GitPlatformProvider(Protocol):
    name: str

    def detect(self, repo_path: Path) -> CanonicalRepoRef | None: ...

    def list_pull_requests(
        self, ref: CanonicalRepoRef, since: datetime | None = None
    ) -> list[CanonicalPullRequest]: ...

    def list_issues(
        self, ref: CanonicalRepoRef, since: datetime | None = None
    ) -> list[CanonicalIssue]: ...
