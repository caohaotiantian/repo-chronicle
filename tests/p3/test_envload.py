from __future__ import annotations

import os
from pathlib import Path

from repo_chronicle.envload import load_dotenv, load_project_env
from repo_chronicle.narrative.providers import OpenAICompatibleProvider, build_provider


def test_load_dotenv_does_not_override(tmp_path: Path, monkeypatch) -> None:
    envf = tmp_path / ".env"
    envf.write_text("OPENAI_API_KEY=from-file\nOPENAI_MODEL=file-model\n", encoding="utf-8")
    monkeypatch.setenv("OPENAI_API_KEY", "from-env")
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    loaded = load_dotenv(envf, override=False)
    assert loaded
    assert os.environ["OPENAI_API_KEY"] == "from-env"
    assert os.environ["OPENAI_MODEL"] == "file-model"


def test_provider_reads_openai_model(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://example.com/v1")
    monkeypatch.setenv("OPENAI_MODEL", "GLM-5.1")
    p = OpenAICompatibleProvider()
    assert p.model == "GLM-5.1"
    assert p.base_url == "http://example.com/v1"
    assert p.api_key == "sk-test"


def test_build_provider_with_key(monkeypatch) -> None:
    monkeypatch.delenv("REPO_CHRONICLE_FORCE_RULE_NARRATIVE", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_MODEL", "GLM-5.1")
    p = build_provider({"narrative": {"enabled": True, "provider": "openai_compatible"}})
    assert p.name == "openai_compatible"
