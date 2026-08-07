"""SQLite access layer."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from repo_chronicle.config import SCHEMA_VERSION, db_path, ensure_chronicle_dir
from repo_chronicle.models import CommitRecord, OverviewData
from repo_chronicle.store.schema import SCHEMA_SQL


class Store:
    def __init__(self, repo_path: Path, *, create: bool = True) -> None:
        self.repo_path = repo_path.resolve()
        self.path = db_path(self.repo_path)
        if not create and not self.path.is_file():
            raise FileNotFoundError("not initialized; run repo-chronicle init")
        if create:
            ensure_chronicle_dir(self.repo_path)
        self._conn = sqlite3.connect(self.path, timeout=30.0)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA busy_timeout=30000")
        self._conn.executescript(SCHEMA_SQL)
        if create:
            self.set_meta("schema_version", str(SCHEMA_VERSION))

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> Store:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def set_meta(self, key: str, value: str) -> None:
        self._conn.execute(
            "INSERT INTO index_meta(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        self._conn.commit()

    def get_meta(self, key: str, default: str | None = None) -> str | None:
        row = self._conn.execute(
            "SELECT value FROM index_meta WHERE key=?", (key,)
        ).fetchone()
        return row["value"] if row else default

    def clear_git_tables(self) -> None:
        self._conn.executescript(
            "DELETE FROM trailers; DELETE FROM commit_files; DELETE FROM commits;"
        )
        self._conn.commit()

    def replace_all_commits(self, commits: Iterable[CommitRecord], head: str) -> int:
        """Atomic full replace of git commit tables + head meta."""
        rows = list(commits)
        self._conn.execute("BEGIN")
        try:
            self._conn.execute("DELETE FROM trailers")
            self._conn.execute("DELETE FROM commit_files")
            self._conn.execute("DELETE FROM commits")
            n = self._upsert_commits_tx(rows)
            self._conn.execute(
                "INSERT INTO index_meta(key, value) VALUES('head_sha', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (head,),
            )
            now = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            self._conn.execute(
                "INSERT INTO index_meta(key, value) VALUES('last_full_index_at', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (now,),
            )
            self._conn.execute(
                "INSERT INTO index_meta(key, value) VALUES('schema_version', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (str(SCHEMA_VERSION),),
            )
            self._conn.commit()
            return n
        except Exception:
            self._conn.rollback()
            raise

    def _upsert_commits_tx(self, commits: list[CommitRecord]) -> int:
        n = 0
        for c in commits:
            self._conn.execute(
                """
                INSERT INTO commits(sha, author_name, author_email, authored_at,
                  summary, body, parents_json, is_merge)
                VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(sha) DO UPDATE SET
                  author_name=excluded.author_name,
                  author_email=excluded.author_email,
                  authored_at=excluded.authored_at,
                  summary=excluded.summary,
                  body=excluded.body,
                  parents_json=excluded.parents_json,
                  is_merge=excluded.is_merge
                """,
                (
                    c.sha,
                    c.author_name,
                    c.author_email,
                    c.authored_at,
                    c.summary,
                    c.body,
                    json.dumps(c.parents),
                    1 if c.is_merge else 0,
                ),
            )
            self._conn.execute("DELETE FROM commit_files WHERE sha=?", (c.sha,))
            self._conn.execute("DELETE FROM trailers WHERE sha=?", (c.sha,))
            for f in c.files:
                self._conn.execute(
                    """
                    INSERT INTO commit_files(sha, path, change_type, additions, deletions, old_path)
                    VALUES(?,?,?,?,?,?)
                    """,
                    (
                        c.sha,
                        f.path,
                        f.change_type,
                        f.additions,
                        f.deletions,
                        f.old_path,
                    ),
                )
            for t in c.trailers:
                self._conn.execute(
                    "INSERT OR IGNORE INTO trailers(sha, key, value) VALUES(?,?,?)",
                    (c.sha, t.key, t.value),
                )
            n += 1
        return n

    def upsert_commits(self, commits: Iterable[CommitRecord]) -> int:
        rows = list(commits)
        self._conn.execute("BEGIN")
        try:
            n = self._upsert_commits_tx(rows)
            self._conn.commit()
            return n
        except Exception:
            self._conn.rollback()
            raise

    def commit_count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS n FROM commits").fetchone()
        return int(row["n"])

    def author_count(self) -> int:
        row = self._conn.execute(
            "SELECT COUNT(DISTINCT author_email || author_name) AS n FROM commits"
        ).fetchone()
        return int(row["n"])

    def date_range(self) -> tuple[str | None, str | None]:
        row = self._conn.execute(
            "SELECT MIN(authored_at) AS a, MAX(authored_at) AS b FROM commits"
        ).fetchone()
        if not row or row["a"] is None:
            return None, None

        def fmt(ts: int) -> str:
            return datetime.fromtimestamp(ts, tz=timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )

        return fmt(int(row["a"])), fmt(int(row["b"]))

    def files_touched(self) -> int:
        row = self._conn.execute(
            "SELECT COUNT(DISTINCT path) AS n FROM commit_files"
        ).fetchone()
        return int(row["n"])

    def pr_count(self, platform: str | None = None) -> int:
        if platform:
            row = self._conn.execute(
                "SELECT COUNT(*) AS n FROM pull_requests WHERE platform=?",
                (platform,),
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) AS n FROM pull_requests"
            ).fetchone()
        return int(row["n"])

    def issue_count(self, platform: str | None = None) -> int:
        if platform:
            row = self._conn.execute(
                "SELECT COUNT(*) AS n FROM issues WHERE platform=?",
                (platform,),
            ).fetchone()
        else:
            row = self._conn.execute("SELECT COUNT(*) AS n FROM issues").fetchone()
        return int(row["n"])

    def list_epochs(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT id, title, start_at, end_at, rank FROM epochs ORDER BY rank"
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            ev = self._conn.execute(
                "SELECT id FROM events WHERE epoch_id=? ORDER BY authored_at",
                (r["id"],),
            ).fetchall()
            cc = self._conn.execute(
                "SELECT COUNT(*) AS n FROM commits WHERE authored_at BETWEEN ? AND ?",
                (r["start_at"], r["end_at"]),
            ).fetchone()

            def fmt(ts: int) -> str:
                return datetime.fromtimestamp(ts, tz=timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                )

            out.append(
                {
                    "id": r["id"],
                    "title": r["title"],
                    "start": fmt(int(r["start_at"])),
                    "end": fmt(int(r["end_at"])),
                    "commit_count": int(cc["n"]),
                    "event_ids": [e["id"] for e in ev],
                }
            )
        return out

    def top_decisions(self, limit: int = 10) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT id, title, status, confidence FROM decisions
            ORDER BY confidence DESC, id LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "title": r["title"],
                "status": r["status"],
                "confidence": float(r["confidence"]),
            }
            for r in rows
        ]

    def narrative_stats(self) -> dict[str, Any]:
        row = self._conn.execute(
            "SELECT COUNT(*) AS n FROM narrative_blocks"
        ).fetchone()
        return {"enabled": True, "blocks_count": int(row["n"]), "stale": False}

    def list_narrative_blocks(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT id, slot, ref_id, text, inputs_hash, model, generated_at
            FROM narrative_blocks
            """
        ).fetchall()
        return [
            {
                "id": r["id"],
                "slot": r["slot"],
                "ref_id": r["ref_id"],
                "text": r["text"],
                "inputs_hash": r["inputs_hash"],
                "model": r["model"],
                "generated_at": int(r["generated_at"]),
            }
            for r in rows
        ]

    def upsert_narrative_blocks(self, rows: list[dict[str, Any]]) -> None:
        self._conn.execute("BEGIN")
        try:
            for r in rows:
                self._conn.execute(
                    """
                    INSERT INTO narrative_blocks(
                      id, slot, ref_id, text, inputs_hash, model, generated_at
                    ) VALUES(?,?,?,?,?,?,?)
                    ON CONFLICT(id) DO UPDATE SET
                      text=excluded.text,
                      inputs_hash=excluded.inputs_hash,
                      model=excluded.model,
                      generated_at=excluded.generated_at
                    """,
                    (
                        r["id"],
                        r["slot"],
                        r.get("ref_id"),
                        r["text"],
                        r["inputs_hash"],
                        r.get("model"),
                        int(r["generated_at"]),
                    ),
                )
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise

    def build_overview(self, config: dict[str, Any]) -> OverviewData:
        head = self.get_meta("head_sha") or ""
        indexed_at = self.get_meta("last_full_index_at") or ""
        start, end = self.date_range()
        platforms_cfg = config.get("platforms", {})
        platforms: dict[str, Any] = {}
        for name in ("github", "gitcode"):
            p = platforms_cfg.get(name, {})
            enabled = bool(
                platforms_cfg.get("enabled", True) and p.get("enabled", True)
            )
            platforms[name] = {
                "enabled": enabled,
                "synced": self.get_meta(f"platform:{name}:last_sync_at") is not None,
                "pr_count": self.pr_count(name),
                "issue_count": self.issue_count(name),
            }
        narr_cfg = config.get("narrative", {})
        narr = self.narrative_stats()
        narr["enabled"] = bool(narr_cfg.get("enabled", True))
        return OverviewData(
            repo_path=str(self.repo_path),
            head=head,
            indexed_at=indexed_at,
            schema_version=SCHEMA_VERSION,
            metrics={
                "total_commits": self.commit_count(),
                "total_authors": self.author_count(),
                "date_range": [start, end],
                "total_files_touched": self.files_touched(),
            },
            epochs=self.list_epochs(),
            top_decisions=self.top_decisions(),
            platforms=platforms,
            narrative=narr,
        )

    # --- analysis + query helpers (P2) ---

    def clear_analysis_tables(self) -> None:
        self._conn.executescript(
            """
            DELETE FROM graph_edges;
            DELETE FROM evidence;
            DELETE FROM decision_paths;
            DELETE FROM decisions;
            DELETE FROM events;
            DELETE FROM epochs;
            """
        )
        self._conn.commit()

    def list_commits_full(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT sha, author_name, author_email, authored_at, summary, body,
                   parents_json, is_merge
            FROM commits ORDER BY authored_at ASC, sha ASC
            """
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            files = self._conn.execute(
                "SELECT path, change_type FROM commit_files WHERE sha=?",
                (r["sha"],),
            ).fetchall()
            trailers = self._conn.execute(
                "SELECT key, value FROM trailers WHERE sha=?",
                (r["sha"],),
            ).fetchall()
            out.append(
                {
                    "sha": r["sha"],
                    "authored_at": int(r["authored_at"]),
                    "summary": r["summary"],
                    "body": r["body"] or "",
                    "is_merge": int(r["is_merge"]),
                    "paths": [f["path"] for f in files],
                    "change_types": [f["change_type"] for f in files],
                    "trailers": [(t["key"], t["value"]) for t in trailers],
                }
            )
        return out

    def pr_links_by_sha(self) -> dict[str, list[str]]:
        rows = self._conn.execute(
            "SELECT sha, pr_id FROM pr_commit_links"
        ).fetchall()
        out: dict[str, list[str]] = {}
        for r in rows:
            out.setdefault(r["sha"], []).append(r["pr_id"])
        return out

    def list_pull_requests_raw(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT id, number, title, body FROM pull_requests"
        ).fetchall()
        return [
            {
                "id": r["id"],
                "number": int(r["number"]),
                "title": r["title"],
                "body": r["body"] or "",
            }
            for r in rows
        ]

    def list_pull_requests_export(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT id, platform, number, title, body, state, draft, author_login,
                   base_ref, head_ref, merged_at, url
            FROM pull_requests
            ORDER BY COALESCE(merged_at, 0) DESC, number DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        out = []
        for r in rows:
            shas = [
                x["sha"]
                for x in self._conn.execute(
                    "SELECT sha FROM pr_commit_links WHERE pr_id=?",
                    (r["id"],),
                ).fetchall()
            ]
            out.append(
                {
                    "id": r["id"],
                    "platform": r["platform"],
                    "number": int(r["number"]),
                    "title": r["title"],
                    "body": (r["body"] or "")[:2000],
                    "state": r["state"],
                    "draft": bool(r["draft"]),
                    "author": r["author_login"],
                    "base_ref": r["base_ref"],
                    "head_ref": r["head_ref"],
                    "merged_at": r["merged_at"],
                    "url": r["url"],
                    "linked_commit_shas": shas[:30],
                }
            )
        return out

    def list_issues_export(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT id, platform, number, title, body, state, labels_json,
                   author_login, created_at, closed_at, url
            FROM issues
            ORDER BY COALESCE(created_at, 0) DESC, number DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "platform": r["platform"],
                "number": int(r["number"]),
                "title": r["title"],
                "body": (r["body"] or "")[:1500],
                "state": r["state"],
                "labels": json.loads(r["labels_json"] or "[]"),
                "author": r["author_login"],
                "created_at": r["created_at"],
                "closed_at": r["closed_at"],
                "url": r["url"],
            }
            for r in rows
        ]

    def hot_paths(self, limit: int = 80) -> list[str]:
        rows = self._conn.execute(
            """
            SELECT path, COUNT(*) AS n FROM commit_files
            GROUP BY path ORDER BY n DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [r["path"] for r in rows]

    def replace_analysis(self, epochs, events, decisions) -> None:
        """Persist epoch/event/decision drafts (duck-typed)."""
        self._conn.execute("BEGIN")
        try:
            self._conn.execute("DELETE FROM graph_edges")
            self._conn.execute("DELETE FROM evidence")
            self._conn.execute("DELETE FROM decision_paths")
            self._conn.execute("DELETE FROM decisions")
            self._conn.execute("DELETE FROM events")
            self._conn.execute("DELETE FROM epochs")

            for e in epochs:
                self._conn.execute(
                    """
                    INSERT INTO epochs(id, title, start_at, end_at, summary_facts_json, rank)
                    VALUES(?,?,?,?,?,?)
                    """,
                    (
                        e.id,
                        e.title,
                        e.start_at,
                        e.end_at,
                        "{}",
                        e.rank,
                    ),
                )

            for ev in events:
                self._conn.execute(
                    """
                    INSERT INTO events(
                      id, epoch_id, title, event_type, primary_sha, shas_json,
                      paths_json, linked_pr_ids_json, importance, authored_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        ev.id,
                        ev.epoch_id,
                        ev.title,
                        ev.event_type,
                        ev.primary_sha,
                        json.dumps(ev.shas),
                        json.dumps(ev.paths),
                        json.dumps(ev.linked_pr_ids),
                        float(ev.importance),
                        ev.authored_at,
                    ),
                )
                if ev.epoch_id:
                    self._conn.execute(
                        """
                        INSERT INTO graph_edges(id, src_type, src_id, dst_type, dst_id, rel)
                        VALUES(?,?,?,?,?,?)
                        """,
                        (
                            f"edge-in_epoch-{ev.id}",
                            "event",
                            ev.id,
                            "epoch",
                            ev.epoch_id,
                            "in_epoch",
                        ),
                    )
                for pr in ev.linked_pr_ids:
                    self._conn.execute(
                        """
                        INSERT INTO graph_edges(id, src_type, src_id, dst_type, dst_id, rel)
                        VALUES(?,?,?,?,?,?)
                        """,
                        (
                            f"edge-pr-{ev.id}-{pr}",
                            "event",
                            ev.id,
                            "pr",
                            pr,
                            "linked_pr",
                        ),
                    )

            for d in decisions:
                self._conn.execute(
                    """
                    INSERT INTO decisions(
                      id, title, context, decision, consequences, alternatives_json,
                      status, confidence, source_type, created_at_commit, stale
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,0)
                    """,
                    (
                        d.id,
                        d.title,
                        d.context,
                        d.decision,
                        d.consequences,
                        json.dumps(d.alternatives),
                        d.status,
                        float(d.confidence),
                        d.source_type,
                        d.created_at_commit,
                    ),
                )
                for i, evd in enumerate(d.evidence):
                    eid = f"{d.id}-ev-{i}"
                    self._conn.execute(
                        """
                        INSERT INTO evidence(id, decision_id, kind, ref, quote)
                        VALUES(?,?,?,?,?)
                        """,
                        (eid, d.id, evd.kind, evd.ref, evd.quote),
                    )
                    self._conn.execute(
                        """
                        INSERT INTO graph_edges(id, src_type, src_id, dst_type, dst_id, rel)
                        VALUES(?,?,?,?,?,?)
                        """,
                        (
                            f"edge-evd-{eid}",
                            "evidence",
                            eid,
                            "decision",
                            d.id,
                            "evidence_of",
                        ),
                    )
                for p in d.paths:
                    self._conn.execute(
                        "INSERT OR IGNORE INTO decision_paths(decision_id, path) VALUES(?,?)",
                        (d.id, p),
                    )
                    self._conn.execute(
                        """
                        INSERT INTO graph_edges(id, src_type, src_id, dst_type, dst_id, rel)
                        VALUES(?,?,?,?,?,?)
                        """,
                        (
                            f"edge-gov-{d.id}-{hash(p) & 0xFFFFFFFF:x}",
                            "decision",
                            d.id,
                            "path",
                            p,
                            "governs",
                        ),
                    )

            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise

    def query_timeline(
        self,
        *,
        since: str | None = None,
        until: str | None = None,
        path: str | None = None,
        limit: int = 100,
        enrich: bool = True,
    ) -> dict[str, Any]:
        from repo_chronicle.analyze.summarize import (
            module_themes,
            synthesize_event_summary,
        )

        rows = self._conn.execute(
            """
            SELECT id, epoch_id, title, event_type, primary_sha, shas_json, paths_json,
                   linked_pr_ids_json, importance, authored_at
            FROM events ORDER BY authored_at ASC
            """
        ).fetchall()
        events: list[dict[str, Any]] = []
        for r in rows:
            ts = r["authored_at"] or 0
            iso = datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
            if since and iso < since:
                continue
            if until and iso > until:
                continue
            paths = json.loads(r["paths_json"] or "[]")
            if path and not any(
                p == path or p.startswith(path.rstrip("/") + "/") for p in paths
            ):
                continue
            shas = json.loads(r["shas_json"] or "[]")
            if r["primary_sha"] and r["primary_sha"] not in shas:
                shas = [r["primary_sha"], *shas]
            prs = json.loads(r["linked_pr_ids_json"] or "[]")
            item: dict[str, Any] = {
                "id": r["id"],
                "epoch_id": r["epoch_id"],
                "title": r["title"],
                "event_type": r["event_type"],
                "primary_sha": r["primary_sha"],
                "shas": shas,
                "commit_count": max(len(shas), 1),
                "authored_at": iso,
                "paths": paths,
                "modules": module_themes(paths, top_n=4) if enrich else [],
                "linked_pr_ids": prs,
                "importance": float(r["importance"] or 0),
            }
            if enrich and shas:
                # supporting commits (evidence), not the headline
                placeholders = ",".join("?" * min(len(shas), 40))
                commit_rows = self._conn.execute(
                    f"""
                    SELECT sha, summary, authored_at, author_name
                    FROM commits WHERE sha IN ({placeholders})
                    ORDER BY authored_at ASC
                    """,
                    shas[:40],
                ).fetchall()
                subjects = [c["summary"] for c in commit_rows] or [r["title"]]
                day0 = (
                    datetime.fromtimestamp(
                        int(commit_rows[0]["authored_at"]), tz=timezone.utc
                    ).strftime("%Y-%m-%d")
                    if commit_rows
                    else iso[:10]
                )
                day1 = (
                    datetime.fromtimestamp(
                        int(commit_rows[-1]["authored_at"]), tz=timezone.utc
                    ).strftime("%Y-%m-%d")
                    if commit_rows
                    else iso[:10]
                )
                range_s = day0 if day0 == day1 else f"{day0} → {day1}"
                item["summary"] = synthesize_event_summary(
                    subjects,
                    event_type=r["event_type"] or "other",
                    paths=paths,
                    commit_count=len(shas),
                    pr_count=len(prs),
                    authored_range=range_s,
                )
                item["commits"] = [
                    {
                        "sha": c["sha"],
                        "summary": c["summary"],
                        "authored_at": datetime.fromtimestamp(
                            int(c["authored_at"]), tz=timezone.utc
                        ).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "author": c["author_name"],
                    }
                    for c in commit_rows
                ]
                item["date_range"] = [day0, day1]
            else:
                item["summary"] = ""
                item["commits"] = []
            events.append(item)
            if len(events) >= limit:
                break
        return {"events": events, "total": len(events)}

    def query_why(
        self,
        *,
        path: str | None = None,
        q: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        rows = self._conn.execute(
            """
            SELECT id, title, context, decision, consequences, alternatives_json,
                   status, confidence, source_type, created_at_commit
            FROM decisions
            """
        ).fetchall()
        decisions: list[dict[str, Any]] = []
        q_l = (q or "").lower()
        for r in rows:
            d_paths = [
                x["path"]
                for x in self._conn.execute(
                    "SELECT path FROM decision_paths WHERE decision_id=?",
                    (r["id"],),
                ).fetchall()
            ]
            if path and not any(
                p == path or p.startswith(path.rstrip("/") + "/") or path in p
                for p in d_paths
            ):
                # also allow path match in context/title
                blob = f"{r['title']} {r['context']} {r['decision']}"
                if path not in blob:
                    continue
            if q_l:
                blob = f"{r['title']} {r['context']} {r['decision']}".lower()
                if q_l not in blob:
                    continue
            evidence = [
                {
                    "kind": e["kind"],
                    "ref": e["ref"],
                    "quote": e["quote"],
                }
                for e in self._conn.execute(
                    "SELECT kind, ref, quote FROM evidence WHERE decision_id=?",
                    (r["id"],),
                ).fetchall()
            ]
            decisions.append(
                {
                    "id": r["id"],
                    "title": r["title"],
                    "context": r["context"],
                    "decision": r["decision"],
                    "consequences": r["consequences"],
                    "alternatives_rejected": json.loads(
                        r["alternatives_json"] or "[]"
                    ),
                    "status": r["status"],
                    "confidence": float(r["confidence"]),
                    "source_type": r["source_type"],
                    "paths": d_paths,
                    "evidence": evidence,
                }
            )
        decisions.sort(key=lambda d: (-d["confidence"], d["id"]))
        decisions = decisions[:limit]
        return {
            "query": {"path": path, "q": q},
            "decisions": decisions,
            "total": len(decisions),
        }

    def query_history(self, path: str, *, limit: int = 100) -> dict[str, Any]:
        rows = self._conn.execute(
            """
            SELECT cf.sha, cf.change_type, cf.additions, cf.deletions,
                   c.authored_at, c.author_name, c.summary
            FROM commit_files cf
            JOIN commits c ON c.sha = cf.sha
            WHERE cf.path = ? OR cf.path LIKE ?
            ORDER BY c.authored_at DESC
            LIMIT ?
            """,
            (path, path.rstrip("/") + "/%", limit),
        ).fetchall()
        changes = []
        for r in rows:
            iso = datetime.fromtimestamp(int(r["authored_at"]), tz=timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
            changes.append(
                {
                    "sha": r["sha"],
                    "authored_at": iso,
                    "author": r["author_name"],
                    "summary": r["summary"],
                    "change_type": r["change_type"],
                    "additions": int(r["additions"]),
                    "deletions": int(r["deletions"]),
                }
            )
        return {"path": path, "changes": changes, "total": len(changes)}

    def query_search(self, text: str, *, limit: int = 30) -> dict[str, Any]:
        q = f"%{text}%"
        hits: list[dict[str, Any]] = []
        for r in self._conn.execute(
            """
            SELECT sha, summary FROM commits
            WHERE summary LIKE ? OR body LIKE ? LIMIT ?
            """,
            (q, q, limit),
        ).fetchall():
            hits.append(
                {
                    "kind": "commit",
                    "id": r["sha"],
                    "title": r["summary"],
                    "score": 1.0,
                    "snippet": r["summary"][:200],
                }
            )
        for r in self._conn.execute(
            """
            SELECT id, title, decision FROM decisions
            WHERE title LIKE ? OR decision LIKE ? OR context LIKE ? LIMIT ?
            """,
            (q, q, q, limit),
        ).fetchall():
            hits.append(
                {
                    "kind": "decision",
                    "id": r["id"],
                    "title": r["title"],
                    "score": 1.0,
                    "snippet": (r["decision"] or "")[:200],
                }
            )
        for r in self._conn.execute(
            """
            SELECT id, title FROM events WHERE title LIKE ? LIMIT ?
            """,
            (q, limit),
        ).fetchall():
            hits.append(
                {
                    "kind": "event",
                    "id": r["id"],
                    "title": r["title"],
                    "score": 1.0,
                    "snippet": r["title"][:200],
                }
            )
        hits = hits[:limit]
        return {"text": text, "hits": hits, "total": len(hits)}
