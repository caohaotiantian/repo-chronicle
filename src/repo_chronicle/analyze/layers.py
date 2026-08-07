"""Heuristic architectural layer tags from path segments.

Pattern inspired by Understand-Anything's layer-detector (directory heuristics),
reimplemented for our path-only facts model (Apache-2.0).
"""

from __future__ import annotations

from typing import Any

# Order matters: first match wins.
LAYER_PATTERNS: list[tuple[list[str], str, str]] = [
    (["routes", "controller", "handler", "endpoint", "api", "router"], "api", "HTTP / API"),
    (["service", "usecase", "use-case", "business", "domain"], "service", "业务逻辑"),
    (
        ["model", "entity", "schema", "database", "db", "migration", "repository", "store"],
        "data",
        "数据与持久化",
    ),
    (
        ["component", "view", "page", "screen", "layout", "widget", "ui", "frontend", "web"],
        "ui",
        "界面",
    ),
    (
        ["middleware", "interceptor", "guard", "filter", "auth", "security"],
        "middleware",
        "中间件 / 鉴权",
    ),
    (
        ["client", "integration", "external", "sdk", "adapter", "platform"],
        "external",
        "外部集成",
    ),
    (
        ["worker", "job", "queue", "cron", "consumer", "scheduler", "background"],
        "jobs",
        "后台任务",
    ),
    (["util", "helper", "lib", "common", "shared", "utils"], "util", "工具库"),
    (["test", "spec", "__test__", "__tests__", "tests", "fixtures"], "test", "测试"),
    (["config", "setting", "settings", "env", "deploy", "docker", "ci"], "config", "配置 / 部署"),
    (["docs", "doc", "readme", "documentation"], "docs", "文档"),
]

LAYER_COLORS: dict[str, str] = {
    "api": "#6cb6ff",
    "service": "#c9a6ff",
    "data": "#3dd68c",
    "ui": "#e8b84a",
    "middleware": "#ff9f43",
    "external": "#5c7cfa",
    "jobs": "#ff7b82",
    "util": "#7d8da3",
    "test": "#5a6a80",
    "config": "#a8b3c4",
    "docs": "#8b9cb3",
    "other": "#4a5568",
}


def _segment_matches(seg: str, pat: str) -> bool:
    """Exact segment or plural; avoid startswith false positives (doc⊂docker)."""
    if seg == pat or seg == pat + "s":
        return True
    # allow hyphen/underscore compounds: api-handler, user_service
    if f"-{pat}" in f"-{seg}" or f"_{pat}" in f"_{seg}":
        parts = seg.replace("-", "_").split("_")
        return pat in parts or (pat + "s") in parts
    return False


def match_layer(path: str) -> dict[str, str]:
    """Return {id, name, color} for a file/module path."""
    normalized = path.replace("\\", "/").lower()
    segments = [s for s in normalized.split("/") if s]
    # strip extension on last segment for matching
    if segments and "." in segments[-1]:
        segments = segments[:-1] + [segments[-1].rsplit(".", 1)[0]]
    for patterns, layer_id, layer_name in LAYER_PATTERNS:
        for seg in segments:
            for pat in patterns:
                if _segment_matches(seg, pat):
                    return {
                        "id": layer_id,
                        "name": layer_name,
                        "color": LAYER_COLORS.get(layer_id, LAYER_COLORS["other"]),
                    }
    # top-level dir as weak signal
    if segments:
        top = segments[0]
        if top in ("src", "lib", "pkg", "packages", "app"):
            return {
                "id": "service",
                "name": "业务逻辑",
                "color": LAYER_COLORS["service"],
            }
    return {
        "id": "other",
        "name": "其他",
        "color": LAYER_COLORS["other"],
    }


def annotate_paths(paths: list[str]) -> list[dict[str, Any]]:
    out = []
    for p in paths:
        layer = match_layer(p)
        out.append({"path": p, "layer": layer["id"], "layer_name": layer["name"], "color": layer["color"]})
    return out


def layer_legend() -> list[dict[str, str]]:
    seen: list[dict[str, str]] = []
    ids = {lid for _, lid, _ in LAYER_PATTERNS} | {"other"}
    names = {lid: name for _, lid, name in LAYER_PATTERNS}
    names["other"] = "其他"
    for lid in sorted(ids):
        seen.append(
            {
                "id": lid,
                "name": names.get(lid, lid),
                "color": LAYER_COLORS.get(lid, LAYER_COLORS["other"]),
            }
        )
    return seen
