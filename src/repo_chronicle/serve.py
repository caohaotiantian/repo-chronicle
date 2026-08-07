"""Minimal static file server for report data."""

from __future__ import annotations

import http.server
import socketserver
import webbrowser
from functools import partial
from pathlib import Path

from repo_chronicle.config import chronicle_dir
from repo_chronicle.export.bundle import export_report


def serve_report(
    repo_path: Path,
    *,
    port: int = 8787,
    data_dir: Path | None = None,
    open_browser: bool = False,
) -> None:
    repo_path = repo_path.resolve()
    if data_dir is None:
        data_dir = chronicle_dir(repo_path) / "export"
        export_report(repo_path, data_dir)
    else:
        data_dir = data_dir.resolve()
        if not (data_dir / "chronicle.bundle.json").is_file():
            export_report(repo_path, data_dir)

    # Prefer built UI if present
    ui_dist = Path(__file__).resolve().parents[2] / "report" / "dist"
    root = ui_dist if (ui_dist / "index.html").is_file() else data_dir

    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
    with socketserver.TCPServer(("127.0.0.1", port), handler) as httpd:
        url = f"http://127.0.0.1:{port}/"
        print(f"Serving {root} at {url}", flush=True)
        if open_browser:
            webbrowser.open(url)
        httpd.serve_forever()
