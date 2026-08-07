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
