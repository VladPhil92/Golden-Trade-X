#!/usr/bin/env python3
"""Reject mutable action references and inconsistent CodeQL pins in workflows."""

from __future__ import annotations

import re
from pathlib import Path

PIN_RE = re.compile(r"^\s*-?\s*uses:\s*([^\s#]+)(?:\s+#.*)?$")
SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")


def find_unpinned_actions(workflow_root: str | Path = ".github/workflows") -> list[str]:
    root = Path(workflow_root)
    failures: list[str] = []
    for path in sorted(root.glob("*.y*ml")):
        for line_no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            match = PIN_RE.match(raw)
            if not match:
                continue
            target = match.group(1)
            if target.startswith("./"):
                continue
            if "@" not in target:
                failures.append(f"{path}:{line_no}: action reference has no @ pin: {target}")
                continue
            action, ref = target.rsplit("@", 1)
            if not action or not SHA_RE.fullmatch(ref):
                failures.append(f"{path}:{line_no}: mutable action ref: {target}")
    return failures


def find_inconsistent_codeql_actions(
    workflow_root: str | Path = ".github/workflows",
) -> list[str]:
    """Require every CodeQL action in a workflow to use the same commit."""
    failures: list[str] = []
    for path in sorted(Path(workflow_root).glob("*.y*ml")):
        pins: dict[str, list[int]] = {}
        for line_no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            match = PIN_RE.match(raw)
            if not match or "@" not in match.group(1):
                continue
            action, ref = match.group(1).rsplit("@", 1)
            if action.lower().startswith("github/codeql-action/"):
                pins.setdefault(ref.lower(), []).append(line_no)
        if len(pins) > 1:
            detail = "; ".join(
                f"{ref} at lines {', '.join(map(str, lines))}"
                for ref, lines in sorted(pins.items())
            )
            failures.append(f"{path}: inconsistent CodeQL action pins: {detail}")
    return failures


def main() -> None:
    failures = find_unpinned_actions() + find_inconsistent_codeql_actions()
    if failures:
        for row in failures:
            print(f"FAIL: {row}")
        raise SystemExit(1)
    print("WORKFLOW SUPPLY-CHAIN PASS — third-party actions pinned to full commit SHAs; CodeQL pins consistent")


if __name__ == "__main__":
    main()
