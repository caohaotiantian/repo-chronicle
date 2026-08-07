#!/usr/bin/env python3
"""Validate skills/repo-chronicle/SKILL.md frontmatter."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "repo-chronicle" / "SKILL.md"


def main() -> int:
    if not SKILL.is_file():
        print(f"missing {SKILL}", file=sys.stderr)
        return 1
    text = SKILL.read_text(encoding="utf-8")
    if not text.startswith("---"):
        print("SKILL.md must start with YAML frontmatter", file=sys.stderr)
        return 1
    m = re.match(r"^---\n([\s\S]*?)\n---\n", text)
    if not m:
        print("invalid frontmatter fence", file=sys.stderr)
        return 1
    fm = m.group(1)
    for key in ("name:", "description:"):
        if key not in fm:
            print(f"missing {key}", file=sys.stderr)
            return 1
    if "name: repo-chronicle" not in fm:
        print("name must be repo-chronicle", file=sys.stderr)
        return 1
    print("skill ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
