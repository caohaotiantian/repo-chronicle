"""Synthesize human-facing titles/summaries from clustered commits.

Events are *aggregates* of commits (1:N). Presentation must lead with the
synthesis; raw SHAs are evidence for drill-down only.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from repo_chronicle.analyze.layers import match_layer

_CONV = re.compile(
    r"^(?P<type>feat|fix|refactor|docs|perf|test|build|ci|chore|style|revert)"
    r"(?:\((?P<scope>[^)]+)\))?!?:\s*(?P<sub>.+)$",
    re.I,
)
_MIRROR = re.compile(r"^\[mirror\]\s*", re.I)
_PR_NUM = re.compile(r"#\d+")
# e.g. openJiuwen-ai/jiuwenswarm#1776: feat(...)
_REPO_PREFIX = re.compile(
    r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:#\d+)?:\s*",
)

TYPE_ZH = {
    "feature": "能力增强",
    "refactor": "结构重构",
    "release": "版本发布",
    "infra": "工程基础设施",
    "docs": "文档",
    "milestone": "里程碑",
    "other": "重要变更",
}

TYPE_FROM_CONV = {
    "feat": "feature",
    "fix": "other",
    "refactor": "refactor",
    "docs": "docs",
    "infra": "infra",
    "build": "infra",
    "ci": "infra",
    "chore": "infra",
    "perf": "feature",
    "test": "other",
}


def strip_commit_noise(summary: str) -> str:
    s = (summary or "").strip()
    s = _MIRROR.sub("", s)
    s = _REPO_PREFIX.sub("", s)
    s = _PR_NUM.sub("", s)
    s = re.sub(r"\s+", " ", s).strip(" -:")
    return s


def parse_conventional(summary: str) -> dict[str, str | None]:
    s = strip_commit_noise(summary)
    m = _CONV.match(s)
    if not m:
        return {"type": None, "scope": None, "subject": s}
    return {
        "type": m.group("type").lower(),
        "scope": (m.group("scope") or "").strip() or None,
        "subject": (m.group("sub") or "").strip(),
    }


def module_themes(paths: list[str], *, top_n: int = 5) -> list[dict[str, Any]]:
    """Top path prefixes (depth 1–2) by touch count, with layer tags."""
    ctr: Counter[str] = Counter()
    for p in paths:
        parts = [x for x in p.replace("\\", "/").split("/") if x]
        if not parts:
            continue
        # skip noisy roots
        if parts[0] in (".git", "node_modules", "dist", "build", "__pycache__"):
            continue
        weight = 1.0
        if parts[0].startswith(".") and parts[0] not in (".github", ".gitlab"):
            weight = 0.12
        # tests are evidence of change, not the story's main character
        if parts[0] in ("tests", "test", "__tests__", "spec") or "unit_test" in parts[0]:
            weight = 0.25
        if any(x in ("tests", "unit_tests", "__tests__") for x in parts):
            weight = min(weight, 0.3)
        # prefer package roots inside monorepos
        if parts[0] in ("packages", "apps", "services") and len(parts) > 1:
            key = "/".join(parts[:2])
        else:
            key = "/".join(parts[:2]) if len(parts) > 1 else parts[0]
        ctr[key] += weight
    out = []
    for key, w in ctr.most_common(top_n * 2):
        layer = match_layer(key)
        out.append(
            {
                "module": key,
                "weight": round(w, 2),
                "layer": layer["id"],
                "layer_name": layer["name"],
            }
        )
        if len(out) >= top_n:
            break
    return out


def synthesize_event_title(
    subjects: list[str],
    *,
    event_type: str,
    paths: list[str],
    commit_count: int,
    scopes: list[str | None] | None = None,
) -> str:
    """Build a non-raw-commit title for a clustered event."""
    themes = module_themes(paths, top_n=3)
    mod_label = "、".join(t["module"].split("/")[-1] for t in themes[:2]) if themes else ""
    type_label = TYPE_ZH.get(event_type, "重要变更")

    # Prefer shared scope
    scope_ctr = Counter(s for s in (scopes or []) if s)
    scope = scope_ctr.most_common(1)[0][0] if scope_ctr else None

    # Best subject: longest non-empty after strip, not identical to type-only
    cleaned = []
    for s in subjects:
        p = parse_conventional(s)
        sub = (p["subject"] or s or "").strip()
        if sub and len(sub) > 4:
            cleaned.append(sub)
    cleaned.sort(key=len, reverse=True)
    subject = cleaned[0] if cleaned else ""

    # Cap subject length
    if len(subject) > 48:
        subject = subject[:46] + "…"

    if scope and subject:
        core = f"{scope}: {subject}"
    elif subject:
        core = subject
    elif mod_label:
        core = f"{mod_label} 相关改动"
    else:
        core = type_label

    # Avoid "feat: feat: ..."
    core = re.sub(r"^(feat|fix|refactor|docs)(\([^)]*\))?:\s*", "", core, flags=re.I)

    suffix = f"（{commit_count} 次提交）" if commit_count > 1 else ""
    if mod_label and mod_label.lower() not in core.lower():
        title = f"{type_label} · {core} · {mod_label}{suffix}"
    else:
        title = f"{type_label} · {core}{suffix}"
    return title[:160]


def synthesize_event_summary(
    subjects: list[str],
    *,
    event_type: str,
    paths: list[str],
    commit_count: int,
    pr_count: int = 0,
    authored_range: str | None = None,
) -> str:
    themes = module_themes(paths, top_n=4)
    type_label = TYPE_ZH.get(event_type, "变更")
    mods = "、".join(t["module"] for t in themes[:3]) if themes else "多处路径"
    layers = sorted({t["layer_name"] for t in themes if t.get("layer_name")})
    layer_s = "、".join(layers[:3]) if layers else ""

    bullets = []
    for s in subjects[:5]:
        p = parse_conventional(s)
        sub = p["subject"] or strip_commit_noise(s)
        if sub and sub not in bullets:
            bullets.append(sub[:80])

    parts = [
        f"这是一次**{type_label}**聚合事件，由 **{commit_count}** 次相关提交归纳而成"
        + (f"，覆盖时间 {authored_range}" if authored_range else "")
        + "。",
        f"主要触及模块：{mods}" + (f"（架构层：{layer_s}）" if layer_s else "") + "。",
    ]
    if pr_count:
        parts.append(f"关联 **{pr_count}** 个 Pull Request。")
    if bullets:
        parts.append("主题包括：" + "；".join(bullets[:4]) + "。")
    parts.append("下方可展开查看支撑该结论的原始提交与文件变更。")
    return "".join(parts)


def synthesize_epoch_title(event_titles: list[str], paths: list[str], rank: int) -> str:
    themes = module_themes(paths, top_n=3)
    if themes:
        mods = " / ".join(t["module"].split("/")[-1] for t in themes[:2])
        return f"阶段 {rank + 1}：{mods} 演进"
    if event_titles:
        # take keywords from first important title
        t = re.sub(r"（\d+ 次提交）$", "", event_titles[0])
        t = re.sub(r"^(能力增强|结构重构|重要变更|版本发布|工程基础设施|文档|里程碑)\s*·\s*", "", t)
        return f"阶段 {rank + 1}：{t[:40]}"
    return f"阶段 {rank + 1}"
