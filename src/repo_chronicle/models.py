"""Domain models (P0 subset + stubs used later)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

ChangeType = Literal["A", "M", "D", "R"]
DecisionStatus = Literal["verified", "fuzzy", "inferred", "imported"]


@dataclass(frozen=True)
class FileChange:
    path: str
    change_type: ChangeType
    additions: int = 0
    deletions: int = 0
    old_path: str | None = None


@dataclass(frozen=True)
class Trailer:
    key: str
    value: str


@dataclass
class CommitRecord:
    sha: str
    author_name: str
    author_email: str
    authored_at: int  # unix seconds UTC
    summary: str
    body: str = ""
    parents: list[str] = field(default_factory=list)
    is_merge: bool = False
    files: list[FileChange] = field(default_factory=list)
    trailers: list[Trailer] = field(default_factory=list)


@dataclass
class IndexResult:
    action: str
    commits_indexed: int
    prs_indexed: int = 0
    issues_indexed: int = 0
    head: str = ""
    duration_ms: int = 0
    warnings: list[str] = field(default_factory=list)


@dataclass
class OverviewData:
    repo_path: str
    head: str
    indexed_at: str
    schema_version: int
    metrics: dict[str, Any]
    epochs: list[dict[str, Any]] = field(default_factory=list)
    top_decisions: list[dict[str, Any]] = field(default_factory=list)
    platforms: dict[str, Any] = field(default_factory=dict)
    narrative: dict[str, Any] = field(default_factory=dict)
