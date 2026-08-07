"""CLI JSON envelope helpers — docs/contracts/cli-json.md."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, is_dataclass
from typing import Any


CLI_JSON_VERSION = 1


def _default(obj: Any) -> Any:
    if is_dataclass(obj):
        return asdict(obj)
    raise TypeError(type(obj))


def emit_success(command: str, data: Any, *, stream=None) -> None:
    stream = stream or sys.stdout
    payload = {
        "ok": True,
        "cli_json_version": CLI_JSON_VERSION,
        "command": command,
        "data": data if not is_dataclass(data) else asdict(data),
    }
    stream.write(json.dumps(payload, ensure_ascii=False, default=_default, indent=2))
    stream.write("\n")


def emit_error(
    command: str,
    code: str,
    message: str,
    *,
    details: dict[str, Any] | None = None,
    stream=None,
    exit_code: int = 1,
) -> None:
    stream = stream or sys.stdout
    payload = {
        "ok": False,
        "cli_json_version": CLI_JSON_VERSION,
        "command": command,
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
        },
    }
    stream.write(json.dumps(payload, ensure_ascii=False, indent=2))
    stream.write("\n")
    raise SystemExit(exit_code)
