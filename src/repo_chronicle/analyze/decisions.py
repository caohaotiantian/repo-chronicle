"""Decision mining — docs/contracts/analysis.md + lore.md (no LLM inference in v1)."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class EvidenceDraft:
    kind: str
    ref: str
    quote: str


@dataclass
class DecisionDraft:
    id: str
    title: str
    context: str
    decision: str
    consequences: str
    alternatives: list[str]
    status: str
    confidence: float
    source_type: str
    created_at_commit: str | None
    paths: list[str] = field(default_factory=list)
    evidence: list[EvidenceDraft] = field(default_factory=list)


_INLINE = re.compile(
    r"(?i)#\s*(DECISION|WHY|TRADEOFF)\s*:\s*(.+)$"
)
_PR_DECISION = re.compile(
    r"(?im)^(?:decision|why we|adr)\s*[:：]\s*(.+)$"
)

LORE_KEYS = {
    "Constraint",
    "Rejected",
    "Directive",
    "Confidence",
    "Scope-risk",
    "Reversibility",
    "Tested",
    "Not-tested",
    "Why",
    "Decision",
}


def _hid(*parts: str) -> str:
    h = hashlib.sha256("|".join(parts).encode()).hexdigest()[:8]
    return h


@dataclass
class CommitDecisionSrc:
    sha: str
    summary: str
    body: str
    trailers: list[tuple[str, str]]
    paths: list[str]


@dataclass
class PrDecisionSrc:
    id: str
    title: str
    body: str
    number: int


def mine_from_trailers(commits: list[CommitDecisionSrc]) -> list[DecisionDraft]:
    out: list[DecisionDraft] = []
    for c in commits:
        lore = [(k, v) for k, v in c.trailers if k in LORE_KEYS]
        if not lore:
            continue
        rejected = [v for k, v in lore if k == "Rejected"]
        constraints = [v for k, v in lore if k == "Constraint"]
        directives = [v for k, v in lore if k == "Directive"]
        whys = [v for k, v in lore if k == "Why"]
        decisions = [v for k, v in lore if k == "Decision"]
        title = decisions[0] if decisions else c.summary
        context_parts = constraints + whys
        if c.body:
            context_parts.insert(0, c.body[:500])
        dec_text = decisions[0] if decisions else c.summary
        consequences = "; ".join(directives) if directives else ""
        evidence = [
            EvidenceDraft(kind="commit", ref=c.sha, quote=f"{k}: {v}")
            for k, v in lore
        ]
        if not evidence:
            continue
        did = f"dec-trailer-{_hid(c.sha, title)}"
        out.append(
            DecisionDraft(
                id=did,
                title=title[:200],
                context="\n".join(context_parts)[:2000],
                decision=dec_text[:1000],
                consequences=consequences[:1000],
                alternatives=rejected,
                status="verified",
                confidence=0.9,
                source_type="trailer",
                created_at_commit=c.sha,
                paths=c.paths[:50],
                evidence=evidence,
            )
        )
    return out


def mine_from_commit_bodies(commits: list[CommitDecisionSrc]) -> list[DecisionDraft]:
    out: list[DecisionDraft] = []
    for c in commits:
        if any(k in LORE_KEYS for k, _ in c.trailers):
            continue  # already covered
        body = (c.body or "").strip()
        if len(body) <= 80:
            continue
        if not re.match(r"^(feat|fix|refactor)(\(|:|!)", c.summary, re.I):
            continue
        quote = body[:240]
        did = f"dec-commit_msg-{_hid(c.sha, c.summary)}"
        out.append(
            DecisionDraft(
                id=did,
                title=c.summary[:200],
                context=body[:1500],
                decision=c.summary,
                consequences="",
                alternatives=[],
                status="fuzzy",
                confidence=0.55,
                source_type="commit_msg",
                created_at_commit=c.sha,
                paths=c.paths[:50],
                evidence=[
                    EvidenceDraft(kind="commit", ref=c.sha, quote=quote)
                ],
            )
        )
    return out


def mine_from_prs(prs: list[PrDecisionSrc]) -> list[DecisionDraft]:
    out: list[DecisionDraft] = []
    for pr in prs:
        body = pr.body or ""
        m = _PR_DECISION.search(body)
        if not m and "ADR" not in body and "decision" not in body.lower():
            continue
        snippet = m.group(1).strip() if m else body[:200]
        did = f"dec-pr-{_hid(pr.id, pr.title)}"
        out.append(
            DecisionDraft(
                id=did,
                title=pr.title[:200],
                context=body[:1500],
                decision=snippet[:500],
                consequences="",
                alternatives=[],
                status="fuzzy",
                confidence=0.55,
                source_type="pr",
                created_at_commit=None,
                paths=[],
                evidence=[
                    EvidenceDraft(kind="pr", ref=pr.id, quote=snippet[:300])
                ],
            )
        )
    return out


def mine_from_adrs(repo_path: Path) -> list[DecisionDraft]:
    out: list[DecisionDraft] = []
    candidates: list[Path] = []
    for rel in ("docs/adr", "docs/ADR", "adr", "ADR"):
        d = repo_path / rel
        if d.is_dir():
            candidates.extend(sorted(d.glob("**/*.md")))
    candidates.extend(sorted(repo_path.glob("ADR-*.md")))
    candidates.extend(sorted(repo_path.glob("docs/ADR-*.md")))

    seen: set[Path] = set()
    for path in candidates:
        if path in seen or not path.is_file():
            continue
        seen.add(path)
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        title = _md_field(text, "Title") or path.stem
        context = _md_field(text, "Context") or ""
        decision = _md_field(text, "Decision") or title
        consequences = _md_field(text, "Consequences") or ""
        rel = str(path.relative_to(repo_path))
        did = f"dec-adr-{_hid(rel, title)}"
        out.append(
            DecisionDraft(
                id=did,
                title=title[:200],
                context=context[:2000],
                decision=decision[:1000],
                consequences=consequences[:1000],
                alternatives=[],
                status="verified",
                confidence=0.9,
                source_type="adr",
                created_at_commit=None,
                paths=[rel],
                evidence=[
                    EvidenceDraft(
                        kind="adr",
                        ref=rel,
                        quote=(decision or title)[:300],
                    )
                ],
            )
        )
    return out


def _md_field(text: str, name: str) -> str | None:
    # ## Context / **Context** / Context:
    patterns = [
        rf"(?im)^##\s+{name}\s*\n+([\s\S]*?)(?=\n##\s|\Z)",
        rf"(?im)^\*\*{name}\*\*\s*:?\s*(.+)$",
        rf"(?im)^{name}\s*:\s*(.+)$",
    ]
    for p in patterns:
        m = re.search(p, text)
        if m:
            return m.group(1).strip()
    return None


def mine_inline_from_files(
    repo_path: Path, paths: list[str], *, limit: int = 200
) -> list[DecisionDraft]:
    """Scan tracked text files for # DECISION: / # WHY: markers (best effort)."""
    out: list[DecisionDraft] = []
    count = 0
    for rel in paths:
        if count >= limit:
            break
        p = repo_path / rel
        if not p.is_file() or p.stat().st_size > 500_000:
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            m = _INLINE.search(line)
            if not m:
                continue
            kind, content = m.group(1).upper(), m.group(2).strip()
            did = f"dec-inline-{_hid(rel, str(i), content)}"
            out.append(
                DecisionDraft(
                    id=did,
                    title=f"{kind}: {content[:120]}",
                    context=f"{rel}:{i}",
                    decision=content[:500],
                    consequences="",
                    alternatives=[],
                    status="fuzzy",
                    confidence=0.55,
                    source_type="inline",
                    created_at_commit=None,
                    paths=[rel],
                    evidence=[
                        EvidenceDraft(
                            kind="quote",
                            ref=f"{rel}:{i}",
                            quote=line.strip()[:300],
                        )
                    ],
                )
            )
            count += 1
            if count >= limit:
                break
    return out


def merge_decisions(batches: list[list[DecisionDraft]]) -> list[DecisionDraft]:
    """Dedup by id; prefer higher confidence."""
    by_id: dict[str, DecisionDraft] = {}
    for batch in batches:
        for d in batch:
            if not d.evidence:
                continue
            prev = by_id.get(d.id)
            if prev is None or d.confidence > prev.confidence:
                by_id[d.id] = d
    return sorted(by_id.values(), key=lambda d: (-d.confidence, d.id))
