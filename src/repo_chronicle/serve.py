"""Report server: static UI + optional AI Q&A over chronicle facts."""

from __future__ import annotations

import json
import shutil
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from repo_chronicle.config import chronicle_dir
from repo_chronicle.envload import load_project_env
from repo_chronicle.export.bundle import export_report


def _ensure_export(repo_path: Path, data_dir: Path) -> Path:
    data_dir.mkdir(parents=True, exist_ok=True)
    if not (data_dir / "chronicle.bundle.json").is_file():
        export_report(repo_path, data_dir)
    # Attach built UI into data dir when available
    ui_dist = Path(__file__).resolve().parents[2] / "report" / "dist"
    if (ui_dist / "index.html").is_file():
        for item in ui_dist.iterdir():
            dest = data_dir / item.name
            if item.is_dir():
                if dest.exists():
                    shutil.rmtree(dest)
                shutil.copytree(item, dest)
            else:
                shutil.copy2(item, dest)
    return data_dir


def _retrieve(bundle: dict[str, Any], question: str, *, limit: int = 12) -> dict[str, Any]:
    q = question.lower()
    tokens = [t for t in q.replace("?", " ").split() if len(t) > 1]

    def score(text: str) -> float:
        t = text.lower()
        s = 0.0
        for tok in tokens:
            if tok in t:
                s += 1.0
        if q and q in t:
            s += 2.0
        return s

    facts = bundle.get("facts") or {}
    events = []
    for e in facts.get("events") or []:
        blob = " ".join(
            [
                e.get("title") or "",
                e.get("event_type") or "",
                e.get("primary_sha") or "",
                " ".join(e.get("paths") or []),
            ]
        )
        sc = score(blob) + float(e.get("importance") or 0) * 0.5
        if sc > 0 or not tokens:
            events.append((sc, e))
    events.sort(key=lambda x: -x[0])
    events = [e for _, e in events[:limit]]

    decisions = []
    for d in facts.get("decisions") or []:
        blob = " ".join(
            [
                d.get("title") or "",
                d.get("decision") or "",
                d.get("context") or "",
                d.get("source_type") or "",
                " ".join(d.get("paths") or []),
                " ".join(
                    (ev.get("quote") or "") for ev in (d.get("evidence") or [])
                ),
            ]
        )
        sc = score(blob) + float(d.get("confidence") or 0)
        if sc > 0 or not tokens:
            decisions.append((sc, d))
    decisions.sort(key=lambda x: -x[0])
    decisions = [d for _, d in decisions[:limit]]

    narr = []
    for b in (bundle.get("narrative") or {}).get("blocks") or []:
        sc = score(b.get("text") or "")
        if sc > 0:
            narr.append(b)
    narr = narr[:6]

    return {
        "metrics": facts.get("metrics") or {},
        "epochs": (facts.get("epochs") or [])[:8],
        "events": [
            {
                "id": e.get("id"),
                "title": e.get("title"),
                "event_type": e.get("event_type"),
                "authored_at": e.get("authored_at"),
                "primary_sha": (e.get("primary_sha") or "")[:12],
                "importance": e.get("importance"),
                "path_count": len(e.get("paths") or []),
            }
            for e in events
        ],
        "decisions": [
            {
                "id": d.get("id"),
                "title": d.get("title"),
                "decision": (d.get("decision") or "")[:400],
                "status": d.get("status"),
                "confidence": d.get("confidence"),
                "source_type": d.get("source_type"),
                "evidence": (d.get("evidence") or [])[:3],
            }
            for d in decisions
        ],
        "narrative_excerpts": [
            {
                "slot": b.get("slot"),
                "ref_id": b.get("ref_id"),
                "text": (b.get("text") or "")[:500],
            }
            for b in narr
        ],
    }


def _ask_llm(question: str, context: dict[str, Any], *, locale: str = "zh-CN") -> str:
    import os

    import httpx

    api_key = (
        os.environ.get("OPENAI_API_KEY")
        or os.environ.get("REPO_CHRONICLE_LLM_API_KEY")
        or os.environ.get("ANTHROPIC_AUTH_TOKEN")
    )
    if not api_key:
        # Local extractive fallback
        lines = ["基于本地编年索引的检索结果（未配置 LLM，规则摘要）：", ""]
        for e in context.get("events") or []:
            lines.append(f"- 事件：{e.get('title')}（{e.get('authored_at', '')[:10]}）")
        for d in context.get("decisions") or []:
            lines.append(
                f"- 决策[{d.get('status')}]：{d.get('title')} — {(d.get('decision') or '')[:120]}"
            )
        if len(lines) == 2:
            lines.append("未找到足够相关条目。可换个问法，例如「认证为什么这样设计」。")
        return "\n".join(lines)

    base = (os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip(
        "/"
    )
    model = (
        os.environ.get("OPENAI_MODEL")
        or os.environ.get("REPO_CHRONICLE_LLM_MODEL")
        or "gpt-4o-mini"
    )
    timeout = float(os.environ.get("REPO_CHRONICLE_LLM_TIMEOUT", "60"))
    system = (
        "你是代码演进编年史助手。只根据给定 JSON 上下文回答用户问题。"
        "引用具体事件/决策标题与 commit/证据；不要编造不存在的事实。"
        "回答简洁、分层：先结论，再要点，必要时列证据。"
        "使用 Markdown。"
    )
    if locale.startswith("zh"):
        system += " 使用简体中文。"
    user = (
        f"问题：{question}\n\n"
        f"上下文 JSON：\n{json.dumps(context, ensure_ascii=False)[:14000]}"
    )
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(
            f"{base}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": 0.2,
            },
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip()


def serve_report(
    repo_path: Path,
    *,
    port: int = 8787,
    data_dir: Path | None = None,
    open_browser: bool = False,
) -> None:
    repo_path = repo_path.resolve()
    load_project_env(repo_path)
    if data_dir is None:
        data_dir = chronicle_dir(repo_path) / "export"
    data_dir = _ensure_export(repo_path, data_dir.resolve())

    bundle_path = data_dir / "chronicle.bundle.json"
    bundle_cache: dict[str, Any] = json.loads(bundle_path.read_text(encoding="utf-8"))

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:  # quieter
            if args and str(args[0]).startswith('"POST /api'):
                super().log_message(fmt, *args)

        def _send(self, code: int, body: bytes, content_type: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path != "/api/ask":
                self._send(404, b'{"error":"not found"}', "application/json")
                return
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                payload = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError:
                self._send(400, b'{"error":"invalid json"}', "application/json")
                return
            question = (payload.get("question") or "").strip()
            if not question:
                self._send(400, b'{"error":"question required"}', "application/json")
                return
            try:
                ctx = _retrieve(bundle_cache, question)
                answer = _ask_llm(
                    question,
                    ctx,
                    locale=(bundle_cache.get("meta") or {}).get("locale") or "zh-CN",
                )
                out = {
                    "ok": True,
                    "answer": answer,
                    "sources": {
                        "events": ctx.get("events") or [],
                        "decisions": ctx.get("decisions") or [],
                    },
                }
                body = json.dumps(out, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except Exception as e:  # noqa: BLE001
                err = json.dumps(
                    {"ok": False, "error": str(e)}, ensure_ascii=False
                ).encode("utf-8")
                self._send(500, err, "application/json; charset=utf-8")

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            if path == "/api/health":
                body = json.dumps({"ok": True, "bundle": True}).encode()
                self._send(200, body, "application/json")
                return
            # static
            rel = path.lstrip("/") or "index.html"
            # prevent path traversal
            target = (data_dir / rel).resolve()
            if not str(target).startswith(str(data_dir.resolve())):
                self._send(403, b"forbidden", "text/plain")
                return
            if target.is_dir():
                target = target / "index.html"
            if not target.is_file():
                self._send(404, b"not found", "text/plain")
                return
            data = target.read_bytes()
            ctype = "application/octet-stream"
            if target.suffix == ".html":
                ctype = "text/html; charset=utf-8"
            elif target.suffix == ".js":
                ctype = "application/javascript; charset=utf-8"
            elif target.suffix == ".css":
                ctype = "text/css; charset=utf-8"
            elif target.suffix == ".json":
                ctype = "application/json; charset=utf-8"
            elif target.suffix == ".ndjson":
                ctype = "application/x-ndjson; charset=utf-8"
            self._send(200, data, ctype)

    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"Serving chronicle report at {url}", flush=True)
    print(f"Data dir: {data_dir}", flush=True)
    print("AI Q&A: POST /api/ask  {\"question\": \"...\"}", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped", flush=True)
    finally:
        httpd.server_close()
