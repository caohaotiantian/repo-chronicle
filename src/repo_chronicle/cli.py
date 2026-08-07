"""repo-chronicle CLI."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer

from repo_chronicle import __version__
from repo_chronicle.envload import load_project_env
from repo_chronicle.git.extractor import GitError
from repo_chronicle.json_out import emit_error, emit_success
from repo_chronicle.export.bundle import export_report
from repo_chronicle.lore.assist import build_lore_message, write_commit
from repo_chronicle.pipeline import init_repo, overview, update_repo
from repo_chronicle import query_api
from repo_chronicle.serve import serve_report

app = typer.Typer(
    name="repo-chronicle",
    help="Code evolution chronicle from git history.",
    add_completion=False,
    no_args_is_help=True,
)
query_app = typer.Typer(help="Query the chronicle index.", no_args_is_help=True)
app.add_typer(query_app, name="query")


def _repo(path: Optional[Path]) -> Path:
    return (path or Path.cwd()).resolve()


@app.callback()
def main_callback() -> None:
    """repo-chronicle — facts, narrative, report, agent tools."""
    # Load .env from cwd / target repo / project root (does not override existing env)
    load_project_env(Path.cwd())


@app.command("version")
def version_cmd(json_out: bool = typer.Option(False, "--json")) -> None:
    if json_out:
        emit_success("version", {"version": __version__})
    else:
        typer.echo(__version__)


@app.command("init")
def init_cmd(
    path: Optional[Path] = typer.Option(None, "--path", help="Repository root"),
    json_out: bool = typer.Option(True, "--json/--text"),
) -> None:
    """Initialize index (full git extract + analysis)."""
    repo = _repo(path)
    try:
        result = init_repo(repo)
    except GitError as e:
        if json_out:
            emit_error("init", "git_error", str(e))
        raise typer.Exit(1) from e
    if json_out:
        emit_success("init", result)
    else:
        typer.echo(f"init ok: {result.commits_indexed} commits, head={result.head[:8]}")


@app.command("update")
def update_cmd(
    path: Optional[Path] = typer.Option(None, "--path"),
    json_out: bool = typer.Option(True, "--json/--text"),
) -> None:
    """Incremental update from last indexed HEAD."""
    repo = _repo(path)
    try:
        result = update_repo(repo)
    except GitError as e:
        if json_out:
            emit_error("update", "git_error", str(e))
        raise typer.Exit(1) from e
    if json_out:
        emit_success("update", result)
    else:
        typer.echo(f"update ok: {result.commits_indexed} new commits")


@app.command("rebuild")
def rebuild_cmd(
    path: Optional[Path] = typer.Option(None, "--path"),
    json_out: bool = typer.Option(True, "--json/--text"),
) -> None:
    """Rebuild git tables and analysis from scratch."""
    repo = _repo(path)
    try:
        result = init_repo(repo, rebuild=True)
    except GitError as e:
        if json_out:
            emit_error("rebuild", "git_error", str(e))
        raise typer.Exit(1) from e
    if json_out:
        emit_success("rebuild", result)
    else:
        typer.echo(f"rebuild ok: {result.commits_indexed} commits")


@query_app.command("overview")
def query_overview(
    path: Optional[Path] = typer.Option(None, "--path"),
    json_out: bool = typer.Option(True, "--json/--text"),
) -> None:
    """Repository chronicle overview."""
    repo = _repo(path)
    try:
        data = overview(repo)
    except FileNotFoundError as e:
        if json_out:
            emit_error("query.overview", "not_initialized", str(e))
        raise typer.Exit(1) from e
    except GitError as e:
        if json_out:
            emit_error("query.overview", "git_error", str(e))
        raise typer.Exit(1) from e
    if json_out:
        emit_success("query.overview", data)
    else:
        typer.echo(
            f"commits={data.metrics['total_commits']} authors={data.metrics['total_authors']} head={data.head[:8] if data.head else '-'}"
        )


@query_app.command("timeline")
def query_timeline(
    path: Optional[Path] = typer.Option(None, "--path", help="Repository root"),
    since: Optional[str] = typer.Option(None, "--since"),
    until: Optional[str] = typer.Option(None, "--until"),
    file_path: Optional[str] = typer.Option(None, "--file", help="Filter by path prefix"),
    limit: int = typer.Option(100, "--limit"),
    json_out: bool = typer.Option(True, "--json/--text"),
) -> None:
    """Timeline events."""
    repo = _repo(path)
    try:
        data = query_api.query_timeline(
            repo, since=since, until=until, path=file_path, limit=limit
        )
    except FileNotFoundError as e:
        if json_out:
            emit_error("query.timeline", "not_initialized", str(e))
        raise typer.Exit(1) from e
    if json_out:
        emit_success("query.timeline", data)
    else:
        for ev in data["events"]:
            typer.echo(f"{ev['authored_at']} {ev['id']} {ev['title']}")


@query_app.command("why")
def query_why(
    path: Optional[Path] = typer.Option(None, "--path", help="Repository root"),
    file_path: Optional[str] = typer.Option(None, "--file", help="Path filter"),
    q: Optional[str] = typer.Option(None, "--q", help="Keyword query"),
    limit: int = typer.Option(20, "--limit"),
    json_out: bool = typer.Option(True, "--json/--text"),
) -> None:
    """Decision / rationale query."""
    repo = _repo(path)
    try:
        data = query_api.query_why(repo, path=file_path, q=q, limit=limit)
    except FileNotFoundError as e:
        if json_out:
            emit_error("query.why", "not_initialized", str(e))
        raise typer.Exit(1) from e
    if json_out:
        emit_success("query.why", data)
    else:
        for d in data["decisions"]:
            typer.echo(f"{d['status']} {d['confidence']:.2f} {d['title']}")


@query_app.command("history")
def query_history(
    file_path: str = typer.Option(..., "--file", help="File or directory path"),
    path: Optional[Path] = typer.Option(None, "--path", help="Repository root"),
    limit: int = typer.Option(100, "--limit"),
    json_out: bool = typer.Option(True, "--json/--text"),
) -> None:
    """Path history."""
    repo = _repo(path)
    try:
        data = query_api.query_history(repo, file_path, limit=limit)
    except FileNotFoundError as e:
        if json_out:
            emit_error("query.history", "not_initialized", str(e))
        raise typer.Exit(1) from e
    if json_out:
        emit_success("query.history", data)
    else:
        for c in data["changes"]:
            typer.echo(f"{c['authored_at']} {c['sha'][:8]} {c['summary']}")


@query_app.command("search")
def query_search(
    q: str = typer.Option(..., "--q", "--query", help="Search keywords"),
    path: Optional[Path] = typer.Option(None, "--path"),
    limit: int = typer.Option(30, "--limit"),
    json_out: bool = typer.Option(True, "--json/--plain"),
) -> None:
    """Keyword search across commits, decisions, events."""
    repo = _repo(path)
    try:
        data = query_api.query_search(repo, q, limit=limit)
    except FileNotFoundError as e:
        if json_out:
            emit_error("query.search", "not_initialized", str(e))
        raise typer.Exit(1) from e
    if json_out:
        emit_success("query.search", data)
    else:
        for h in data["hits"]:
            typer.echo(f"{h['kind']} {h['id']}: {h['title']}")


@query_app.command("impact")
def query_impact(
    file_path: str = typer.Option(..., "--file", help="Seed file or directory path"),
    path: Optional[Path] = typer.Option(None, "--path", help="Repository root"),
    depth: int = typer.Option(2, "--depth", help="Co-change BFS depth"),
    json_out: bool = typer.Option(True, "--json/--text"),
) -> None:
    """Co-change impact blast radius from a path (no AST)."""
    repo = _repo(path)
    try:
        data = query_api.query_impact(repo, file_path, depth=depth)
    except FileNotFoundError as e:
        if json_out:
            emit_error("query.impact", "not_initialized", str(e))
        raise typer.Exit(1) from e
    if json_out:
        emit_success("query.impact", data)
    else:
        typer.echo(
            f"seed={data.get('matched') or data.get('seed')} "
            f"blast={data.get('blast_radius')} depth={depth}"
        )
        for n in (data.get("nodes") or [])[:20]:
            typer.echo(
                f"  hop={n.get('hop')} {n.get('path')} "
                f"score={n.get('impact_score')} layer={n.get('layer')}"
            )


@query_app.command("tour")
def query_tour(
    path: Optional[Path] = typer.Option(None, "--path"),
    max_steps: int = typer.Option(12, "--max-steps"),
    json_out: bool = typer.Option(True, "--json/--text"),
) -> None:
    """Rule-based evolution guided tour (epochs + key events)."""
    repo = _repo(path)
    try:
        data = query_api.query_tour(repo, max_steps=max_steps)
    except FileNotFoundError as e:
        if json_out:
            emit_error("query.tour", "not_initialized", str(e))
        raise typer.Exit(1) from e
    if json_out:
        emit_success("query.tour", data)
    else:
        for s in data.get("steps") or []:
            typer.echo(f"{s['order']}. [{s['kind']}] {s['title']}")


@query_app.command("cochange")
def query_cochange(
    path: Optional[Path] = typer.Option(None, "--path"),
    max_nodes: int = typer.Option(60, "--max-nodes"),
    json_out: bool = typer.Option(True, "--json/--text"),
) -> None:
    """Global co-change graph + communities + layer legend."""
    repo = _repo(path)
    try:
        data = query_api.query_cochange(repo, max_nodes=max_nodes)
    except FileNotFoundError as e:
        if json_out:
            emit_error("query.cochange", "not_initialized", str(e))
        raise typer.Exit(1) from e
    if json_out:
        emit_success("query.cochange", data)
    else:
        typer.echo(
            f"nodes={len(data.get('nodes') or [])} "
            f"edges={len(data.get('edges') or [])} "
            f"communities={len(data.get('communities') or [])}"
        )


@app.command("export")
def export_cmd(
    path: Optional[Path] = typer.Option(None, "--path"),
    out: Path = typer.Option(..., "--out", help="Output directory"),
    skip_narrative: bool = typer.Option(False, "--skip-narrative"),
    json_out: bool = typer.Option(True, "--json/--text"),
) -> None:
    """Export interactive report data bundle + animation frames."""
    repo = _repo(path)
    try:
        data = export_report(repo, out, skip_narrative=skip_narrative)
    except FileNotFoundError as e:
        if json_out:
            emit_error("export.report", "not_initialized", str(e))
        raise typer.Exit(1) from e
    except Exception as e:  # noqa: BLE001
        if json_out:
            emit_error("export.report", "internal", str(e))
        raise typer.Exit(1) from e
    if json_out:
        emit_success("export.report", data)
    else:
        typer.echo(f"exported to {data['out_dir']}")


@app.command("serve")
def serve_cmd(
    path: Optional[Path] = typer.Option(None, "--path"),
    port: int = typer.Option(8787, "--port"),
    data_dir: Optional[Path] = typer.Option(
        None, "--data-dir", help="Pre-exported report dir; default exports to .repo-chronicle/export"
    ),
    open_browser: bool = typer.Option(False, "--open"),
) -> None:
    """Serve interactive report + AI Q&A on localhost."""
    repo = _repo(path)
    try:
        serve_report(repo, port=port, data_dir=data_dir, open_browser=open_browser)
    except FileNotFoundError as e:
        emit_error("serve", "not_initialized", str(e))
    except Exception as e:  # noqa: BLE001
        emit_error("serve", "internal", str(e))


@app.command("commit")
def commit_cmd(
    path: Optional[Path] = typer.Option(None, "--path"),
    assist: bool = typer.Option(True, "--assist/--no-assist"),
    summary: Optional[str] = typer.Option(None, "--summary"),
    body: Optional[str] = typer.Option(None, "--body"),
    constraint: Optional[list[str]] = typer.Option(None, "--constraint"),
    rejected: Optional[list[str]] = typer.Option(None, "--rejected"),
    directive: Optional[list[str]] = typer.Option(None, "--directive"),
    write: bool = typer.Option(
        False, "--write", help="Actually create the git commit (default is dry-run)"
    ),
    json_out: bool = typer.Option(True, "--json/--text"),
) -> None:
    """Lore-assisted commit message (dry-run unless --write)."""
    repo = _repo(path)
    if not assist:
        emit_error("commit", "invalid_args", "only --assist mode is implemented")
    try:
        data = build_lore_message(
            repo,
            summary=summary,
            body=body,
            constraints=constraint,
            rejected=rejected,
            directives=directive,
        )
        if write:
            sha = write_commit(repo, data["message"])
            data["dry_run"] = False
            data["sha"] = sha
    except Exception as e:  # noqa: BLE001
        if json_out:
            emit_error("commit", "git_error", str(e))
        raise typer.Exit(1) from e
    if json_out:
        emit_success("commit.assist", data)
    else:
        typer.echo(data["message"])


if __name__ == "__main__":
    app()
