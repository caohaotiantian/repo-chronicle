"""Test defaults: never call external LLM (project .env may exist)."""

from __future__ import annotations

import os

import pytest


@pytest.fixture(autouse=True)
def _force_rule_narrative(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REPO_CHRONICLE_FORCE_RULE_NARRATIVE", "1")
    # Avoid accidental network from a developer .env during unit tests
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("REPO_CHRONICLE_LLM_API_KEY", raising=False)
