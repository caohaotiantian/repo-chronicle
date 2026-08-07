#!/usr/bin/env python3
"""Check direct Python deps for AGPL/GPL-3 on the required path."""

from __future__ import annotations

import re
import sys

REJECT = re.compile(r"\bagpl\b|gnu affero|\bgpl-3|\bgpl v3|\bgplv3\b", re.I)

DIRECT = (
    "typer",
    "rich",
    "pydantic",
    "pydantic-settings",
    "httpx",
    "tomli-w",
)


def main() -> int:
    try:
        from importlib import metadata
    except ImportError:
        print("skip: no importlib.metadata")
        return 0

    bad: list[str] = []
    checked = 0
    missing: list[str] = []

    for name in DIRECT:
        try:
            meta = metadata.metadata(name)
        except metadata.PackageNotFoundError:
            missing.append(name)
            continue
        lic = (meta.get("License") or meta.get("License-Expression") or "").strip()
        classifiers = meta.get_all("Classifier") or []
        blob = lic + " " + " ".join(classifiers)
        checked += 1
        if REJECT.search(blob):
            bad.append(f"{name}: {lic or 'see classifiers'}")
        elif not lic and not any("License ::" in c for c in classifiers):
            print(f"warn: {name} has no license metadata")

    print(f"checked {checked} direct packages")
    if missing:
        print("not installed in this env:", ", ".join(missing))
    if bad:
        print("REJECTED licenses:")
        for b in bad:
            print(" ", b)
        return 1
    print("license check ok (no AGPL/GPL-3 on direct deps)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
