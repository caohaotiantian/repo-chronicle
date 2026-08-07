"""repo-chronicle CLI."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer

from repo_chronicle import __version__
from repo_chronicle.git.extractor import GitError
from repo_chronicle.json_out import emit_error, emit_success
from repo_chronicle.pipeline import init_repo, overview, update_repo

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
    """Initialize index (full git extract)."""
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
    """Rebuild git tables from scratch."""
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
    """Repository chronicle overview (P0: metrics + empty epochs/decisions)."""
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


# Placeholders so --help documents full surface early
@query_app.command("timeline")
def query_timeline() -> None:
    """Timeline events (available after P2)."""
    emit_error("query.timeline", "internal", "not implemented until P2", exit_code=2)


@query_app.command("why")
def query_why() -> None:
    """Decision / rationale query (available after P2)."""
    emit_error("query.why", "internal", "not implemented until P2", exit_code=2)


@query_app.command("history")
def query_history() -> None:
    """Path history (available after P2)."""
    emit_error("query.history", "internal", "not implemented until P2", exit_code=2)


@query_app.command("search")
def query_search() -> None:
    """Search (available after P2)."""
    emit_error("query.search", "internal", "not implemented until P2", exit_code=2)


if __name__ == "__main__":
    app()
