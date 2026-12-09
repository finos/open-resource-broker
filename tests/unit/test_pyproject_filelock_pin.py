"""Guard: filelock must be split by Python version so pip on 3.11+ never
resolves a release with known advisories (3.10 has no fixed release)."""

from __future__ import annotations

from pathlib import Path

from packaging.requirements import Requirement

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

_PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"


def _filelock_requirements() -> list[Requirement]:
    data = tomllib.loads(_PYPROJECT.read_text())
    lists = list(data["project"].get("optional-dependencies", {}).values())
    lists += [
        [e for e in g if isinstance(e, str)] for g in data.get("dependency-groups", {}).values()
    ]
    lists.append(data["project"].get("dependencies", []))
    reqs = (Requirement(r) for lst in lists for r in lst)
    return [r for r in reqs if r.name == "filelock"]


def _applies(req: Requirement, py: str) -> bool:
    return req.marker is None or req.marker.evaluate({"python_version": py})


def test_filelock_present():
    assert _filelock_requirements()


def test_filelock_floor_on_python_311_plus_is_fixed_release():
    for req in _filelock_requirements():
        if _applies(req, "3.11"):
            assert req.specifier.contains("4.3.0")
            assert not req.specifier.contains("4.2.12"), f"vulnerable floor: {req}"
            assert not req.specifier.contains("4.1.0"), f"vulnerable floor: {req}"


def test_filelock_on_python_310_is_capped_below_fixed_release():
    for req in _filelock_requirements():
        if _applies(req, "3.10"):
            assert req.specifier.contains("4.1.0")
            assert not req.specifier.contains("4.2.1"), f"3.10 cannot install 4.2.x: {req}"
