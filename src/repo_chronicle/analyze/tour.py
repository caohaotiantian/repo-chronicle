"""Usable evolution tour — story steps from aggregated events, not empty epochs."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from repo_chronicle.analyze.summarize import module_themes
from repo_chronicle.store.db import Store


def _iso_day(iso: str | None) -> str:
    return (iso or "")[:10] or "—"


def build_evolution_tour(
    store: Store,
    *,
    max_steps: int = 10,
    min_importance: float = 0.28,
) -> dict[str, Any]:
    """Build a guided walkthrough of the repo's evolution.

    Steps are story beats: overview → epochs (if multi) → top aggregated events
    ordered by time, each with modules to highlight and an openable event id.
    """
    events = store.query_timeline(limit=400, enrich=True).get("events") or []
    epochs = store.list_epochs() if hasattr(store, "list_epochs") else []
    try:
        total_commits = store.commit_count()
    except Exception:  # noqa: BLE001
        total_commits = 0
    try:
        authors = store.author_count()
    except Exception:  # noqa: BLE001
        authors = 0

    # Prefer high-importance story beats, still chronological
    ranked = sorted(events, key=lambda e: -float(e.get("importance") or 0))
    major = [e for e in ranked if float(e.get("importance") or 0) >= min_importance]
    if len(major) < 6:
        major = ranked[: max(8, max_steps)]
    # keep chronological for narrative flow
    major.sort(key=lambda e: e.get("authored_at") or "")

    # Global themes
    all_paths: list[str] = []
    for e in major[:20]:
        all_paths.extend(e.get("paths") or [])
    global_mods = module_themes(all_paths, top_n=5)
    mod_line = "、".join(m["module"] for m in global_mods[:4]) if global_mods else "多模块"

    date0 = _iso_day(events[0]["authored_at"]) if events else "—"
    date1 = _iso_day(events[-1]["authored_at"]) if events else "—"

    steps: list[dict[str, Any]] = []

    # 1. Overview
    steps.append(
        {
            "order": 1,
            "kind": "overview",
            "title": "故事从这里开始",
            "description": (
                f"本仓库在 **{date0} → {date1}** 间留下约 **{total_commits}** 次提交、"
                f"**{authors}** 位作者。编年史已将原始提交**聚类提炼**为 "
                f"**{len(events)}** 个关键演进事件（一次事件可对应多次提交）。"
                f"热点模块集中在：{mod_line}。"
            ),
            "event_ids": [],
            "path_hints": [m["module"] for m in global_mods[:4]],
            "modules": global_mods[:4],
            "epoch_id": None,
            "highlight": "metrics",
            "cta": "接下来按时间线走关键拐点。",
        }
    )

    # 2. Epoch chapters (only if 2+ epochs with titles)
    if len(epochs) >= 2:
        for ep in epochs[:4]:
            in_ep = [e for e in major if e.get("epoch_id") == ep.get("id")]
            if not in_ep:
                in_ep = [e for e in events if e.get("epoch_id") == ep.get("id")]
                in_ep = sorted(in_ep, key=lambda x: -float(x.get("importance") or 0))[:4]
            if not in_ep:
                continue
            paths: list[str] = []
            for e in in_ep:
                paths.extend(e.get("paths") or [])
            mods = module_themes(paths, top_n=3)
            top = sorted(in_ep, key=lambda x: -float(x.get("importance") or 0))[:3]
            bullets = "；".join((e.get("title") or "")[:40] for e in top)
            steps.append(
                {
                    "order": 0,
                    "kind": "epoch",
                    "title": ep.get("title") or f"阶段 {ep.get('id')}",
                    "description": (
                        f"该阶段聚焦 **{'、'.join(m['module'] for m in mods) or '多项改动'}**。"
                        f"代表性事件：{bullets}。"
                    ),
                    "event_ids": [e["id"] for e in top],
                    "path_hints": [m["module"] for m in mods],
                    "modules": mods,
                    "epoch_id": ep.get("id"),
                    "highlight": "epoch",
                    "cta": "打开任一事件可查看聚合说明与支撑提交。",
                }
            )

    # 3. Story beats — diversify modules, prefer multi-commit / feature / refactor
    picked: list[dict[str, Any]] = []
    seen_mods: set[str] = set()
    candidates = sorted(
        major,
        key=lambda e: (
            -float(e.get("importance") or 0),
            -int(e.get("commit_count") or 1),
        ),
    )
    # first pass: diverse high-signal
    for e in candidates:
        if e.get("event_type") == "other" and int(e.get("commit_count") or 1) < 2:
            if float(e.get("importance") or 0) < 0.45:
                continue
        mods = e.get("modules") or module_themes(e.get("paths") or [], top_n=2)
        top_mod = mods[0]["module"] if mods else e.get("id", "")
        if top_mod in seen_mods:
            continue
        picked.append(e)
        if top_mod:
            seen_mods.add(top_mod)
        if len(picked) >= max_steps - 2:
            break
    # chronological story order
    picked.sort(key=lambda e: e.get("authored_at") or "")

    for e in picked:
        mods = e.get("modules") or module_themes(e.get("paths") or [], top_n=3)
        n = int(e.get("commit_count") or len(e.get("shas") or []) or 1)
        summary = (e.get("summary") or "").replace("**", "")
        # keep tour text tight
        if len(summary) > 220:
            summary = summary[:218] + "…"
        if not summary:
            summary = (
                f"{_iso_day(e.get('authored_at'))} 的聚合事件，"
                f"由 {n} 次提交归纳，触及 "
                f"{'、'.join(m['module'] for m in mods[:3]) or '多处'}。"
            )
        steps.append(
            {
                "order": 0,
                "kind": "event",
                "title": e.get("title") or "关键演进",
                "description": summary,
                "event_ids": [e["id"]],
                "path_hints": [m["module"] for m in mods[:4]],
                "modules": mods[:4],
                "epoch_id": e.get("epoch_id"),
                "primary_sha": e.get("primary_sha"),
                "importance": e.get("importance"),
                "event_type": e.get("event_type"),
                "commit_count": n,
                "authored_at": e.get("authored_at"),
                "highlight": "event",
                "cta": "查看完整叙事与关联提交",
            }
        )

    # 4. Closing
    steps.append(
        {
            "order": 0,
            "kind": "closing",
            "title": "继续探索",
            "description": (
                "导览结束。你可以用共变图看模块耦合，用热力图看变更节奏，"
                "或在时间线中打开任一事件——正文是提炼后的结论，"
                "原始提交折叠在「关联提交」里。"
            ),
            "event_ids": [],
            "path_hints": [m["module"] for m in global_mods[:3]],
            "modules": global_mods[:3],
            "epoch_id": None,
            "highlight": "explore",
            "cta": "试试搜索模块名，或点击热力图中的高亮格。",
        }
    )

    # Cap + renumber
    if len(steps) > max_steps + 2:
        # keep overview + closing + middle events
        mid = [s for s in steps if s["kind"] not in ("overview", "closing")]
        mid = mid[: max_steps]
        steps = [steps[0], *mid, steps[-1]]
    for i, s in enumerate(steps, 1):
        s["order"] = i

    return {
        "steps": steps,
        "step_count": len(steps),
        "source": "aggregated_events_v2",
        "meta": {
            "event_count": len(events),
            "major_count": len(major),
            "date_range": [date0, date1],
            "hot_modules": global_mods[:5],
        },
    }
