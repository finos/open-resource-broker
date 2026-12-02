"""SDK dependency guards: Go modules stay covered by the licence gate, minimatch stays patched."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MIN_MINIMATCH = (11, 0, 8)


def _version(text: str) -> tuple[int, ...]:
    match = re.search(r"(\d+)\.(\d+)\.(\d+)", text)
    assert match, f"no version in {text!r}"
    return tuple(int(p) for p in match.groups())


def test_go_dependencies_are_covered_by_the_runtime_licence_gate():
    go_mod = (ROOT / "sdk/go/go.mod").read_text(encoding="utf-8")
    if not re.search(r"^\s*require\b", go_mod, re.MULTILINE):
        return  # no Go dependency yet, nothing for the gate to scan
    gate = (ROOT / "dev-tools/ci/check_runtime_licenses.py").read_text(encoding="utf-8")
    assert "go.mod" in gate or "go.sum" in gate, (
        "sdk/go declares dependencies but the runtime licence gate does not scan Go"
    )


def test_typescript_sdk_pins_a_patched_minimatch():
    package = json.loads((ROOT / "sdk/typescript/package.json").read_text(encoding="utf-8"))
    assert _version(package["overrides"]["minimatch"]) >= MIN_MINIMATCH
    lock = json.loads((ROOT / "sdk/typescript/package-lock.json").read_text(encoding="utf-8"))
    assert _version(lock["packages"]["node_modules/minimatch"]["version"]) >= MIN_MINIMATCH
