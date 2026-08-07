"""LLM narrative providers — optional; default may use rule-based fallback."""

from __future__ import annotations

import json
import os
from typing import Any, Protocol

import httpx


class NarrativeProvider(Protocol):
    name: str

    def generate(self, slot: str, facts_pack: dict[str, Any], *, locale: str) -> str: ...


class RuleProvider:
    name = "none"

    def generate(self, slot: str, facts_pack: dict[str, Any], *, locale: str) -> str:
        from repo_chronicle.narrative.templates import rule_based_text

        return rule_based_text(slot, facts_pack, locale=locale)


class OpenAICompatibleProvider:
    name = "openai_compatible"

    def __init__(
        self,
        *,
        base_url: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        api_key_env: str = "REPO_CHRONICLE_LLM_API_KEY",
    ) -> None:
        # Align with common agent/.env conventions:
        # OPENAI_API_KEY, OPENAI_BASE_URL, OPENAI_MODEL
        self.base_url = (
            base_url
            or os.environ.get("OPENAI_BASE_URL")
            or "https://api.openai.com/v1"
        ).rstrip("/")
        self.model = (
            model
            or os.environ.get("REPO_CHRONICLE_LLM_MODEL")
            or os.environ.get("OPENAI_MODEL")
            or "gpt-4o-mini"
        )
        self.api_key = (
            api_key
            or os.environ.get(api_key_env)
            or os.environ.get("OPENAI_API_KEY")
            or os.environ.get("ANTHROPIC_AUTH_TOKEN")  # some gateways reuse token
        )

    def generate(self, slot: str, facts_pack: dict[str, Any], *, locale: str) -> str:
        if not self.api_key:
            raise RuntimeError("llm_api_key_missing")
        system = (
            "You write concise software project chronicle narratives. "
            "Use ONLY facts in the JSON pack. Do not invent commits, dates, or decisions. "
            "If evidence is thin, say so. Output plain text only."
        )
        if locale.startswith("zh"):
            system += " Write in Simplified Chinese."
        user = (
            f"Slot: {slot}\n"
            f"Facts pack (JSON):\n{json.dumps(facts_pack, ensure_ascii=False)[:12000]}\n"
            "Write the narrative for this slot only."
        )
        timeout = float(os.environ.get("REPO_CHRONICLE_LLM_TIMEOUT", "30"))
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "temperature": 0.2,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()


class OllamaProvider:
    name = "ollama"

    def __init__(
        self,
        *,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        self.base_url = (base_url or "http://127.0.0.1:11434").rstrip("/")
        self.model = model or "llama3.2"

    def generate(self, slot: str, facts_pack: dict[str, Any], *, locale: str) -> str:
        prompt = (
            f"Slot={slot} locale={locale}. Use only this JSON facts pack, no invention:\n"
            f"{json.dumps(facts_pack, ensure_ascii=False)[:12000]}\n"
            "Write the chronicle narrative."
        )
        with httpx.Client(timeout=120.0) as client:
            resp = client.post(
                f"{self.base_url}/api/generate",
                json={"model": self.model, "prompt": prompt, "stream": False},
            )
            resp.raise_for_status()
            return (resp.json().get("response") or "").strip()


def build_provider(config: dict[str, Any]) -> NarrativeProvider:
    narr = config.get("narrative", {})
    if not narr.get("enabled", True):
        return RuleProvider()
    # Host-agent / CI / tests: force local rule narratives (no external LLM)
    if os.environ.get("REPO_CHRONICLE_FORCE_RULE_NARRATIVE", "").lower() in (
        "1",
        "true",
        "yes",
    ):
        return RuleProvider()
    name = (narr.get("provider") or "openai_compatible").lower()
    if name in ("none", "rule", "rules", "host", "agent"):
        # host/agent = host LLM writes prose; CLI only emits facts/rules
        return RuleProvider()
    if name == "ollama":
        return OllamaProvider(
            base_url=narr.get("base_url"),
            model=narr.get("model"),
        )
    provider = OpenAICompatibleProvider(
        base_url=narr.get("base_url"),
        model=narr.get("model"),
        api_key_env=narr.get("api_key_env", "REPO_CHRONICLE_LLM_API_KEY"),
    )
    # Default-on LLM, but silent rule mode when no key is configured
    if not provider.api_key:
        return RuleProvider()
    return provider
