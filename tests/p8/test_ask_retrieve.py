from repo_chronicle.serve import _retrieve


def test_retrieve_finds_decision() -> None:
    bundle = {
        "facts": {
            "metrics": {"total_commits": 1},
            "epochs": [],
            "events": [
                {
                    "id": "evt-1",
                    "title": "feat: add auth jwt",
                    "event_type": "feature",
                    "authored_at": "2024-01-01T00:00:00Z",
                    "primary_sha": "abc",
                    "importance": 0.8,
                    "paths": ["src/auth.py"],
                }
            ],
            "decisions": [
                {
                    "id": "dec-1",
                    "title": "Use JWT for auth",
                    "decision": "stateless tokens",
                    "context": "mobile clients",
                    "status": "fuzzy",
                    "confidence": 0.7,
                    "source_type": "commit_msg",
                    "evidence": [{"kind": "commit", "ref": "abc", "quote": "jwt"}],
                    "paths": ["src/auth.py"],
                }
            ],
        },
        "narrative": {"blocks": []},
    }
    ctx = _retrieve(bundle, "为什么用 JWT 认证")
    assert any("JWT" in (d.get("title") or "") for d in ctx["decisions"]) or any(
        "jwt" in (e.get("title") or "").lower() for e in ctx["events"]
    )
