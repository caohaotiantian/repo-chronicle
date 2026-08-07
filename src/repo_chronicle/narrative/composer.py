"""Compose narrative blocks with cache + LLM fallback to rules."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from repo_chronicle.narrative.providers import build_provider
from repo_chronicle.narrative.templates import (
    TEMPLATE_VERSION,
    facts_pack_for_slot,
    rule_based_text,
)
from repo_chronicle.store.db import Store


def _hash_pack(pack: dict[str, Any]) -> str:
    raw = json.dumps(pack, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def _snapshot(store: Store) -> dict[str, Any]:
    epochs = store.list_epochs()
    tl = store.query_timeline(limit=500)
    # lightweight decisions list for packs
    why = store.query_why(limit=100)
    start, end = store.date_range()
    return {
        "metrics": {
            "total_commits": store.commit_count(),
            "total_authors": store.author_count(),
            "date_range": [start, end],
            "total_files_touched": store.files_touched(),
        },
        "epochs": epochs,
        "events": tl["events"],
        "decisions": why["decisions"],
    }


def compose_narrative(
    repo_path: Path,
    store: Store,
    config: dict[str, Any],
    *,
    force: bool = False,
) -> dict[str, Any]:
    """Generate/cache narrative blocks. Always facts-safe; LLM optional with fallback."""
    narr_cfg = config.get("narrative", {})
    locale = narr_cfg.get("locale", "zh-CN")
    provider = build_provider(config)
    snap = _snapshot(store)
    blocks: list[dict[str, Any]] = []
    warnings: list[str] = []

    jobs: list[tuple[str, str | None]] = [("repo_abstract", None)]
    for ep in snap["epochs"][:20]:
        jobs.append(("epoch_summary", ep["id"]))
    # top events by importance
    top_events = sorted(
        snap["events"], key=lambda e: -float(e.get("importance") or 0)
    )[:15]
    for ev in top_events:
        jobs.append(("event_story", ev["id"]))
    for dec in snap["decisions"][:10]:
        jobs.append(("decision_rationale", dec["id"]))
    jobs.append(("closing", None))

    existing = {
        (r["slot"], r["ref_id"], r["inputs_hash"]): r
        for r in store.list_narrative_blocks()
    }

    new_rows: list[dict[str, Any]] = []
    for slot, ref_id in jobs:
        pack = facts_pack_for_slot(slot, snap, ref_id)
        ih = _hash_pack(pack)
        key = (slot, ref_id, ih)
        if not force and key in existing:
            blocks.append(existing[key])
            continue
        text = ""
        model = provider.name
        try:
            text = provider.generate(slot, pack, locale=locale)
            if not text.strip():
                raise RuntimeError("empty_llm_output")
        except Exception as e:  # noqa: BLE001
            warnings.append(f"narrative_fallback:{slot}:{e}")
            text = rule_based_text(slot, pack, locale=locale)
            model = "none"
        row = {
            "id": f"nar-{slot}-{ref_id or 'root'}-{ih[:8]}",
            "slot": slot,
            "ref_id": ref_id,
            "text": text,
            "inputs_hash": ih,
            "model": model,
            "generated_at": int(time.time()),
        }
        new_rows.append(row)
        blocks.append(row)

    if new_rows:
        store.upsert_narrative_blocks(new_rows)

    return {
        "provider": provider.name,
        "template_version": TEMPLATE_VERSION,
        "blocks": blocks,
        "warnings": warnings,
        "generated_at": datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
