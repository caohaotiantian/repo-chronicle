from __future__ import annotations

import httpx

from repo_chronicle.platforms.base import CanonicalRepoRef
from repo_chronicle.platforms.github import GitHubProvider
from repo_chronicle.platforms.sync import upsert_issues, upsert_pull_requests
from repo_chronicle.store.db import Store


def test_github_list_and_store(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/pulls") and "/reviews" not in path and "/commits" not in path:
            return httpx.Response(
                200,
                json=[
                    {
                        "number": 1,
                        "title": "Add feature",
                        "body": "Decision: use JWT\nWhy: stateless",
                        "state": "closed",
                        "draft": False,
                        "user": {"login": "alice"},
                        "base": {"ref": "main"},
                        "head": {"ref": "feat"},
                        "merged_at": "2024-01-02T00:00:00Z",
                        "html_url": "https://github.com/acme/demo/pull/1",
                        "updated_at": "2024-01-02T00:00:00Z",
                    }
                ],
            )
        if path.endswith("/reviews"):
            return httpx.Response(
                200,
                json=[
                    {
                        "id": 9,
                        "user": {"login": "bob"},
                        "state": "APPROVED",
                        "body": "LGTM",
                        "submitted_at": "2024-01-02T01:00:00Z",
                    }
                ],
            )
        if path.endswith("/commits"):
            return httpx.Response(
                200, json=[{"sha": "abc123def456"}]
            )
        if path.endswith("/issues"):
            return httpx.Response(
                200,
                json=[
                    {
                        "number": 2,
                        "title": "Bug",
                        "body": "broken",
                        "state": "open",
                        "user": {"login": "alice"},
                        "labels": [{"name": "bug"}],
                        "created_at": "2024-01-01T00:00:00Z",
                        "html_url": "https://github.com/acme/demo/issues/2",
                        "updated_at": "2024-01-01T00:00:00Z",
                    },
                    {
                        "number": 1,
                        "title": "PR as issue",
                        "pull_request": {"url": "x"},
                        "state": "closed",
                        "user": {"login": "alice"},
                        "updated_at": "2024-01-02T00:00:00Z",
                    },
                ],
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport, base_url="https://api.github.com")
    provider = GitHubProvider(token="fake", client=client, fetch_details=True)
    ref = CanonicalRepoRef(
        platform="github", owner="acme", name="demo", remote_url="https://github.com/acme/demo"
    )
    prs = provider.list_pull_requests(ref)
    issues = provider.list_issues(ref)
    assert len(prs) == 1
    assert prs[0].id == "github:pr:1"
    assert prs[0].reviews[0].author == "bob"
    assert prs[0].linked_commit_shas == ["abc123def456"]
    assert len(issues) == 1
    assert issues[0].id == "github:2"

    repo = tmp_path / "r"
    repo.mkdir()
    with Store(repo) as store:
        assert upsert_pull_requests(store, prs) == 1
        assert upsert_issues(store, issues) == 1
        assert store.pr_count("github") == 1
        assert store.issue_count("github") == 1
