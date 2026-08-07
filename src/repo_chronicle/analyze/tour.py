"""Rule-based evolution tour from epochs + key events.

Inspired by Understand-Anything guided tours (ordered walkthrough),
adapted to chronicle time order + importance (no LLM required for base tour).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from repo_chronicle.store.db import Store


def _iso(ts: int | None) -> str | None:
    if ts is None:
        return None
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%d")
    except (TypeError, ValueError, OSError):
        return None


def build_evolution_tour(
    store: Store,
    *,
    max_steps: int = 12,
    min_importance: float = 0.25,
) -> dict[str, Any]:
    epochs = store._conn.execute(
        """
        SELECT id, title, start_at, end_at, rank
        FROM epochs ORDER BY start_at ASC, rank ASC
        """
    ).fetchall()
    events = store.query_timeline(limit=500).get("events") or []
    events_sorted = sorted(
        events,
        key=lambda e: (e.get("authored_at") or "", -(e.get("importance") or 0)),
    )
    major = [
        e
        for e in events_sorted
        if float(e.get("importance") or 0) >= min_importance
    ]
    if len(major) < 4:
        major = events_sorted[: max_steps * 2]

    try:
        total_commits = store._conn.execute(
            "SELECT COUNT(*) AS n FROM commits"
        ).fetchone()["n"]
    except Exception:  # noqa: BLE001
        total_commits = 0

    steps: list[dict[str, Any]] = []
    order = 1

    steps.append(
        {
            "order": order,
            "kind": "overview",
            "title": "仓库全景",
            "description": (
                f"本导览按时间顺序介绍 {len(epochs)} 个演进阶段与关键事件；"
                f"索引提交约 {total_commits}。"
            ),
            "event_ids": [],
            "path_hints": [],
            "epoch_id": None,
        }
    )
    order += 1

    if epochs:
        for ep in epochs:
            in_ep = [
                e
                for e in major
                if e.get("epoch_id") == ep["id"]
            ]
            if not in_ep:
                in_ep = [
                    e for e in events_sorted if e.get("epoch_id") == ep["id"]
                ][:3]
            # estimate commit density via time window (optional)
            paths: list[str] = []
            for e in in_ep[:4]:
                for p in e.get("paths") or []:
                    if p not in paths:
                        paths.append(p)
                if len(paths) >= 8:
                    break
            title = ep["title"] or f"阶段 {ep['id']}"
            start = _iso(ep["start_at"])
            end = _iso(ep["end_at"])
            range_s = f"{start or '?'} → {end or '?'}"
            steps.append(
                {
                    "order": order,
                    "kind": "epoch",
                    "title": title,
                    "description": (
                        f"时间窗 {range_s}，重点事件 {len(in_ep)} 个。"
                        + (
                            f" 代表路径：{', '.join(paths[:4])}。"
                            if paths
                            else ""
                        )
                    ),
                    "event_ids": [e["id"] for e in in_ep[:5]],
                    "path_hints": paths[:8],
                    "epoch_id": ep["id"],
                    "start": start,
                    "end": end,
                }
            )
            order += 1
            if order > max_steps:
                break
    else:
        for e in major:
            paths = (e.get("paths") or [])[:6]
            steps.append(
                {
                    "order": order,
                    "kind": "event",
                    "title": e.get("title") or e.get("event_type") or "事件",
                    "description": (
                        f"{(e.get('authored_at') or '')[:10]} · {e.get('event_type')} · "
                        f"重要度 {(e.get('importance') or 0):.2f}"
                        + (f"。涉及 {len(paths)} 个路径。" if paths else "。")
                    ),
                    "event_ids": [e["id"]],
                    "path_hints": paths,
                    "epoch_id": e.get("epoch_id"),
                    "primary_sha": e.get("primary_sha"),
                }
            )
            order += 1
            if order > max_steps:
                break

    steps = steps[:max_steps]
    for i, s in enumerate(steps, 1):
        s["order"] = i

    return {
        "steps": steps,
        "step_count": len(steps),
        "source": "rule_epochs_events",
    }
