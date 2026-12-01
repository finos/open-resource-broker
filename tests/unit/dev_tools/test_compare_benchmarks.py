"""Tests for the benchmark comparison used by the pull request performance gate."""

import json
import sys
from pathlib import Path

import pytest

_DEV_TOOLS_PATH = str(Path(__file__).parents[3] / "dev-tools" / "ci")
if _DEV_TOOLS_PATH not in sys.path:
    sys.path.insert(0, _DEV_TOOLS_PATH)

import compare_benchmarks as cb  # type: ignore[import]  # noqa: E402


def _report(path: Path, medians: dict[str, float]) -> Path:
    path.write_text(
        json.dumps(
            {"benchmarks": [{"name": n, "stats": {"median": m}} for n, m in medians.items()]}
        )
    )
    return path


@pytest.mark.unit
def test_within_ratio_passes(tmp_path: Path) -> None:
    base = _report(tmp_path / "b.json", {"t": 1.0})
    head = _report(tmp_path / "h.json", {"t": 1.4})
    assert cb.main([str(base), str(head)]) == 0


@pytest.mark.unit
def test_slowdown_fails_and_lists_offenders(tmp_path: Path) -> None:
    base = _report(tmp_path / "b.json", {"slow": 1.0, "fine": 1.0})
    head = _report(tmp_path / "h.json", {"slow": 2.0, "fine": 1.0})
    out = tmp_path / "offenders.txt"
    assert cb.main([str(base), str(head), "--offenders-out", str(out)]) == 1
    assert out.read_text() == "slow\n"


@pytest.mark.unit
def test_missing_base_is_neutral_and_warns(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    head = _report(tmp_path / "h.json", {"t": 5.0})
    assert cb.main([str(tmp_path / "missing.json"), str(head)]) == 0
    assert "::warning::" in capsys.readouterr().out


@pytest.mark.unit
def test_new_tests_without_base_entry_are_ignored(tmp_path: Path) -> None:
    base = _report(tmp_path / "b.json", {"old": 1.0})
    head = _report(tmp_path / "h.json", {"old": 1.0, "new": 99.0})
    assert cb.main([str(base), str(head)]) == 0
