from __future__ import annotations

import httpx

from repo_chronicle.platforms.base import CanonicalRepoRef
from repo_chronicle.platforms.gitcode import GitCodeProvider


def test_gitcode_list_prs_issues() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/pulls"):
            return httpx.Response(
                200,
                json=[
                    {
                        "number": 3,
                        "title": "GC PR",
                        "body": "hello",
                        "state": "open",
                        "user": {"login": "carol"},
                        "base": {"ref": "main"},
                        "head": {"ref": "x"},
                        "updated_at": "2024-06-01T00:00:00Z",
                        "html_url": "https://gitcode.com/o/p/pulls/3",
                    }
                ],
            )
        if request.url.path.endswith("/issues"):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "number": 5,
                            "title": "GC issue",
                            "description": "d",
                            "state": "open",
                            "author": {"username": "carol"},
                            "labels": ["enhancement"],
                            "created_at": "2024-06-01T00:00:00Z",
                            "updated_at": "2024-06-01T00:00:00Z",
                        }
                    ]
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    client = httpx.Client(
        transport=transport, base_url="https://api.gitcode.com/api/v5"
    )
    provider = GitCodeProvider(token="fake", client=client)
    ref = CanonicalRepoRef(platform="gitcode", owner="o", name="p")
    prs = provider.list_pull_requests(ref)
    issues = provider.list_issues(ref)
    assert len(prs) == 1
    assert prs[0].id == "gitcode:pr:3"
    assert len(issues) == 1
    assert issues[0].id == "gitcode:5"
    assert issues[0].author == "carol"
