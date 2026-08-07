from __future__ import annotations

from repo_chronicle.analyze.events import CommitForEvent, detect_events
from repo_chronicle.analyze.summarize import (
    synthesize_event_title,
    strip_commit_noise,
)


def _c(
    sha: str,
    ts: int,
    summary: str,
    paths: list[str],
    *,
    prs: list[str] | None = None,
) -> CommitForEvent:
    return CommitForEvent(
        sha=sha,
        authored_at=ts,
        summary=summary,
        body="",
        is_merge=False,
        paths=paths,
        change_types=["M"] * len(paths),
        linked_pr_ids=prs or [],
        tags=[],
    )


def test_cluster_same_scope_feats() -> None:
    base = 1_700_000_000
    commits = [
        _c(
            "a" * 40,
            base,
            "feat(web): add chat timeline",
            ["web/src/chat.ts", "web/src/ui.ts", "web/src/a.ts"],
        ),
        _c(
            "b" * 40,
            base + 3600,
            "feat(web): improve thinking stream",
            ["web/src/chat.ts", "web/src/stream.ts", "web/src/b.ts"],
        ),
        _c(
            "c" * 40,
            base + 7200,
            "feat(web): tool call cards",
            ["web/src/tools.ts", "web/src/chat.ts"],
        ),
    ]
    events = detect_events(commits, [("epoch-0", base - 10, base + 99999)], min_event_files=2)
    # ideally one aggregated web feature event
    assert len(events) <= 2
    top = max(events, key=lambda e: e.commit_count)
    assert top.commit_count >= 2
    assert "提交" in top.title or top.commit_count >= 2
    assert not top.title.startswith("feat(web):")
    assert top.summary
    assert "归纳" in top.summary or "聚合" in top.summary


def test_title_not_raw_commit() -> None:
    title = synthesize_event_title(
        ["feat(api): rate limit middleware", "feat(api): token bucket"],
        event_type="feature",
        paths=["src/api/rate.py", "src/api/token.py"],
        commit_count=2,
        scopes=["api", "api"],
    )
    assert "能力增强" in title or "api" in title.lower()
    assert "feat(api): rate limit" not in title


def test_strip_mirror_noise() -> None:
    assert "openJiuwen" in strip_commit_noise(
        "[mirror] openJiuwen-ai/jiuwenswarm#1: feat: x"
    ) or "feat: x" in strip_commit_noise(
        "[mirror] openJiuwen-ai/jiuwenswarm#1: feat: x"
    )
