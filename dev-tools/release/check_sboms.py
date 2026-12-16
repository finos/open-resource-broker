"""Fail unless the three release SBOM files exist, are non-empty and parse.

python-sbom.json (pip-audit JSON), python-sbom-cyclonedx.json (CycloneDX) and
python-sbom-spdx.json (SPDX). Standard library only.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

FILES = {
    "python-sbom.json": lambda d: isinstance(d, (dict, list)) and bool(d),
    "python-sbom-cyclonedx.json": lambda d: (
        isinstance(d, dict) and d.get("bomFormat") == "CycloneDX"
    ),
    "python-sbom-spdx.json": lambda d: isinstance(d, dict) and bool(d.get("spdxVersion")),
}


def check(root: Path) -> list[str]:
    """Problems found in the three SBOM files under ``root``; empty when all are present and valid."""
    problems = []
    for name, valid in FILES.items():
        path = root / name
        if not path.is_file() or path.stat().st_size == 0:
            problems.append(f"{name} is missing or empty")
            continue
        try:
            data: Any = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            problems.append(f"{name} is not valid JSON: {exc}")
            continue
        if not valid(data):
            problems.append(f"{name} does not have the expected format")
    return problems


def main(argv: list[str] | None = None) -> int:
    """Check the SBOM files in a directory and report problems on stderr."""
    root = Path((argv or sys.argv[1:] or ["."])[0])
    problems = check(root)
    for p in problems:
        sys.stderr.write(f"::error::{p}\n")
    if not problems:
        sys.stdout.write("all three SBOM files are present and valid\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
