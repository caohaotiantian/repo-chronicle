from __future__ import annotations

import subprocess
from pathlib import Path

from repo_chronicle.analyze.impact import (
    build_cochange_from_store,
    impact_walk,
    label_communities,
    query_impact,
)
from repo_chronicle.analyze.layers import match_layer
from repo_chronicle.analyze.tour import build_evolution_tour
from repo_chronicle.pipeline import init_repo
from repo_chronicle.query_api import query_cochange, query_impact as qi, query_tour
from repo_chronicle.store.db import Store


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def _seed_repo(root: Path) -> Path:
    repo = root / "proj"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "dev@example.com")
    _git(repo, "config", "user.name", "Dev")
    (repo / "src" / "service").mkdir(parents=True)
    (repo / "src" / "api").mkdir(parents=True)
    (repo / "src" / "service" / "core.py").write_text("x=1\n", encoding="utf-8")
    (repo / "src" / "api" / "routes.py").write_text("y=1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "feat: initial service and api")
    (repo / "src" / "service" / "core.py").write_text("x=2\n", encoding="utf-8")
    (repo / "src" / "api" / "routes.py").write_text("y=2\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "refactor: couple api and service")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_core.py").write_text("def test_x():\n    assert True\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "test: cover core")
    return repo


def test_layers() -> None:
    assert match_layer("src/api/routes.py")["id"] == "api"
    assert match_layer("src/service/core.py")["id"] == "service"
    assert match_layer("tests/test_x.py")["id"] == "test"
    # startswith false-positive guards
    assert match_layer("deploy/docker/compose.yml")["id"] == "config"
    assert match_layer("docs/readme.md")["id"] == "docs"
    assert match_layer("src/application/main.py")["id"] != "api"


def test_impact_tour_pipeline(tmp_path: Path) -> None:
    repo = _seed_repo(tmp_path)
    init_repo(repo)

    with Store(repo, create=False) as store:
        graph = build_cochange_from_store(store, max_nodes=40)
        assert len(graph["nodes"]) >= 2
        assert any(n.get("layer") for n in graph["nodes"])

        seed = "src/service/core.py"
        walk = impact_walk(graph, seed, depth=2)
        assert walk["matched"] is not None
        assert walk["blast_radius"] >= 0

        comms = label_communities(graph)
        # may be empty if few edges, but should not throw
        assert isinstance(comms, list)

        full = query_impact(store, "src/service", depth=2)
        assert "nodes" in full
        assert "blast_radius" in full
        assert "related_events" in full
        # seed force-include: cold-ish path still matches when present
        cold = query_impact(store, "src/service/core.py", depth=2)
        assert cold.get("matched") is not None
        assert "blast_radius" in cold

        empty_shape = impact_walk({"nodes": [], "edges": []}, "nope")
        assert empty_shape["blast_radius"] == 0

        tour = build_evolution_tour(store, max_steps=8)
        assert tour["step_count"] >= 1
        assert tour["steps"][0]["kind"] == "overview"

    # query_api surface
    imp = qi(repo, "src/api", depth=2)
    assert "blast_radius" in imp
    tr = query_tour(repo)
    assert tr["steps"]
    cg = query_cochange(repo)
    assert "layers" in cg
    assert cg["nodes"]
