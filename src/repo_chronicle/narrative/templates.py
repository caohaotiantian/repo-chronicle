"""Fixed narrative slots — docs/contracts/bundle.md."""

from __future__ import annotations

from typing import Any

TEMPLATE_VERSION = "1.0"

SLOTS = (
    "repo_abstract",
    "epoch_summary",
    "event_story",
    "decision_rationale",
    "closing",
)


def facts_pack_for_slot(slot: str, store_snapshot: dict[str, Any], ref_id: str | None) -> dict[str, Any]:
    """Build deterministic facts-only input for a slot."""
    metrics = store_snapshot.get("metrics", {})
    epochs = store_snapshot.get("epochs", [])
    events = store_snapshot.get("events", [])
    decisions = store_snapshot.get("decisions", [])

    if slot == "repo_abstract":
        return {
            "slot": slot,
            "metrics": metrics,
            "epoch_ids": [e["id"] for e in epochs],
            "event_count": len(events),
            "decision_count": len(decisions),
        }
    if slot == "epoch_summary":
        ep = next((e for e in epochs if e["id"] == ref_id), None)
        evs = [e for e in events if e.get("epoch_id") == ref_id][:12]
        return {
            "slot": slot,
            "epoch": ep,
            "events": [
                {"id": e["id"], "title": e["title"], "event_type": e["event_type"]}
                for e in evs
            ],
        }
    if slot == "event_story":
        ev = next((e for e in events if e["id"] == ref_id), None)
        return {"slot": slot, "event": ev}
    if slot == "decision_rationale":
        dec = next((d for d in decisions if d["id"] == ref_id), None)
        return {"slot": slot, "decision": dec}
    if slot == "closing":
        return {"slot": slot, "metrics": metrics, "epoch_count": len(epochs)}
    return {"slot": slot}


def rule_based_text(slot: str, pack: dict[str, Any], locale: str = "zh-CN") -> str:
    """Deterministic fallback narrative (no LLM)."""
    zh = locale.startswith("zh")
    if slot == "repo_abstract":
        m = pack.get("metrics") or {}
        if zh:
            return (
                f"本仓库共 {m.get('total_commits', 0)} 次提交、"
                f"{m.get('total_authors', 0)} 位作者，"
                f"触及 {m.get('total_files_touched', 0)} 个路径；"
                f"编年分为 {len(pack.get('epoch_ids') or [])} 个阶段、"
                f"{pack.get('event_count', 0)} 个事件、"
                f"{pack.get('decision_count', 0)} 条决策记录。"
            )[:500]
        return (
            f"Repository has {m.get('total_commits', 0)} commits, "
            f"{m.get('total_authors', 0)} authors, "
            f"{m.get('total_files_touched', 0)} paths touched; "
            f"{len(pack.get('epoch_ids') or [])} epochs, "
            f"{pack.get('event_count', 0)} events, "
            f"{pack.get('decision_count', 0)} decisions."
        )
    if slot == "epoch_summary":
        ep = pack.get("epoch") or {}
        evs = pack.get("events") or []
        titles = "；".join(e["title"][:40] for e in evs[:5]) if zh else "; ".join(
            e["title"][:40] for e in evs[:5]
        )
        if zh:
            return (
                f"阶段 {ep.get('id')} 自 {ep.get('start')} 至 {ep.get('end')}，"
                f"含 {ep.get('commit_count', 0)} 次提交。"
                f"代表事件：{titles or '（无）'}。"
            )
        return (
            f"Epoch {ep.get('id')} from {ep.get('start')} to {ep.get('end')}, "
            f"{ep.get('commit_count', 0)} commits. Events: {titles or '(none)'}."
        )
    if slot == "event_story":
        ev = pack.get("event") or {}
        if zh:
            return (
                f"事件 {ev.get('id')}（{ev.get('event_type')}）：{ev.get('title')}。"
                f"主提交 {ev.get('primary_sha', '')[:8]}，"
                f"路径约 {len(ev.get('paths') or [])} 个。"
            )
        return (
            f"Event {ev.get('id')} ({ev.get('event_type')}): {ev.get('title')}. "
            f"Primary {ev.get('primary_sha', '')[:8]}, "
            f"{len(ev.get('paths') or [])} paths."
        )
    if slot == "decision_rationale":
        d = pack.get("decision") or {}
        if zh:
            return (
                f"决策「{d.get('title')}」状态 {d.get('status')} "
                f"（置信度 {d.get('confidence')}，来源 {d.get('source_type')}）。"
                f"{(d.get('decision') or '')[:200]}"
            )
        return (
            f"Decision '{d.get('title')}' status={d.get('status')} "
            f"confidence={d.get('confidence')} source={d.get('source_type')}. "
            f"{(d.get('decision') or '')[:200]}"
        )
    if slot == "closing":
        m = pack.get("metrics") or {}
        if zh:
            return (
                f"以上叙事由 facts 槽位生成；后续演进请结合 query why/timeline 核验证据。"
                f"当前统计提交 {m.get('total_commits', 0)}。"
            )
        return (
            f"Narratives are slot-bound to facts; verify with query why/timeline. "
            f"Commits={m.get('total_commits', 0)}."
        )
    return ""
