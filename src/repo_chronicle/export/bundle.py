"""Export chronicle.bundle.json + animation frames."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from repo_chronicle.animation.frames import build_animation
from repo_chronicle.config import load_config
from repo_chronicle.envload import load_project_env
from repo_chronicle.narrative.composer import compose_narrative
from repo_chronicle.store.db import Store


def _config_hash(cfg: dict[str, Any]) -> str:
    raw = json.dumps(cfg, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def export_report(
    repo_path: Path,
    out_dir: Path,
    *,
    skip_narrative: bool = False,
) -> dict[str, Any]:
    repo_path = repo_path.resolve()
    load_project_env(repo_path)
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    anim_dir = out_dir / "animation"
    anim_dir.mkdir(parents=True, exist_ok=True)

    cfg = load_config(repo_path)
    files_written: list[str] = []

    with Store(repo_path, create=False) as store:
        epochs = store.list_epochs()
        events = store.query_timeline(limit=1000)["events"]
        decisions = store.query_why(limit=200)["decisions"]
        pull_requests = store.list_pull_requests_export(limit=100)
        issues = store.list_issues_export(limit=100)
        start, end = store.date_range()
        metrics = {
            "total_commits": store.commit_count(),
            "total_authors": store.author_count(),
            "date_range": [start, end],
            "total_files_touched": store.files_touched(),
            "pull_requests": len(pull_requests),
            "issues": len(issues),
        }

        # graph
        edges = store._conn.execute(
            "SELECT src_type, src_id, dst_type, dst_id, rel FROM graph_edges LIMIT 5000"
        ).fetchall()
        nodes: dict[str, dict[str, Any]] = {}
        edge_list = []
        for e in edges:
            sid, did = e["src_id"], e["dst_id"]
            nodes[sid] = {
                "id": sid,
                "type": e["src_type"],
                "label": sid,
            }
            nodes[did] = {
                "id": did,
                "type": e["dst_type"],
                "label": did,
            }
            edge_list.append(
                {
                    "source": sid,
                    "target": did,
                    "rel": e["rel"],
                }
            )

        narrative: dict[str, Any]
        if skip_narrative or not cfg.get("narrative", {}).get("enabled", True):
            narrative = {
                "provider": "none",
                "template_version": "1.0",
                "blocks": [],
            }
        else:
            # force rule provider in CI-safe path if no key: compose handles fallback
            narrative = compose_narrative(repo_path, store, cfg)

        anim = build_animation(store, cfg, anim_dir)
        files_written.extend(anim.get("files", []))

        bundle = {
            "version": 2,
            "meta": {
                "head": store.get_meta("head_sha") or "",
                "repo_path": str(repo_path),
                "repo_name": repo_path.name,
                "generated_at": datetime.now(tz=timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "config_hash": _config_hash(cfg),
                "analysis_version": store.get_meta("analysis_version") or "1",
                "locale": cfg.get("narrative", {}).get("locale", "zh-CN"),
            },
            "facts": {
                "metrics": metrics,
                "epochs": epochs,
                "events": events,
                "decisions": decisions,
                "pull_requests": pull_requests,
                "issues": issues,
                "graph": {
                    "nodes": list(nodes.values()),
                    "edges": edge_list,
                },
            },
            "narrative": {
                "provider": narrative.get("provider"),
                "template_version": narrative.get("template_version"),
                "blocks": [
                    {
                        "slot": b["slot"],
                        "ref_id": b.get("ref_id"),
                        "text": b["text"],
                        "inputs_hash": b["inputs_hash"],
                        "model": b.get("model"),
                        "generated_at": datetime.fromtimestamp(
                            int(b["generated_at"]), tz=timezone.utc
                        ).strftime("%Y-%m-%dT%H:%M:%SZ")
                        if b.get("generated_at")
                        else None,
                    }
                    for b in narrative.get("blocks", [])
                ],
            },
            "animation": {
                "kind": "module_treemap",
                "manifest": "animation/manifest.json",
                "frames": "animation/frames.ndjson",
            },
        }

    bundle_path = out_dir / "chronicle.bundle.json"
    bundle_path.write_text(
        json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    files_written.append(str(bundle_path.name))

    # Attach built UI if available so `serve` can open interactive report
    ui_dist = Path(__file__).resolve().parents[3] / "report" / "dist"
    if (ui_dist / "index.html").is_file():
        import shutil

        for item in ui_dist.iterdir():
            dest = out_dir / item.name
            if item.is_dir():
                if dest.exists():
                    shutil.rmtree(dest)
                shutil.copytree(item, dest)
            else:
                shutil.copy2(item, dest)
            files_written.append(item.name)

    return {
        "out_dir": str(out_dir),
        "bundle": "chronicle.bundle.json",
        "files_written": files_written,
    }
