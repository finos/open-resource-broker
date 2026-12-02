"""Tests for the benchmark comparison used by the pull request performance gate."""

import json
import os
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


@pytest.mark.unit
def test_base_median_under_the_floor_is_ignored(tmp_path: Path) -> None:
    base = _report(tmp_path / "b.json", {"tiny": 5e-6, "big": 1e-3})
    head = _report(tmp_path / "h.json", {"tiny": 50e-6, "big": 1e-3})
    out = tmp_path / "offenders.txt"
    assert cb.main([str(base), str(head), "--offenders-out", str(out)]) == 0
    assert out.read_text() == ""


@pytest.mark.unit
def test_base_median_at_the_floor_is_compared(tmp_path: Path) -> None:
    base = _report(tmp_path / "b.json", {"t": cb.DEFAULT_FLOOR})
    head = _report(tmp_path / "h.json", {"t": cb.DEFAULT_FLOOR * 2})
    assert cb.main([str(base), str(head)]) == 1


@pytest.mark.unit
@pytest.mark.parametrize("content", ["", "{}", '{"benchmarks": []}', "not json"])
def test_unusable_base_is_neutral_and_warns(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], content: str
) -> None:
    base = tmp_path / "b.json"
    base.write_text(content)
    head = _report(tmp_path / "h.json", {"t": 5.0})
    assert cb.main([str(base), str(head)]) == 0
    assert "::warning::" in capsys.readouterr().out


@pytest.mark.unit
@pytest.mark.parametrize("content", ["", "not json", "{}", '{"benchmarks": [{"name": "t"}]}'])
def test_malformed_head_exits_2_not_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], content: str
) -> None:
    base = _report(tmp_path / "b.json", {"t": 1.0})
    head = tmp_path / "h.json"
    head.write_text(content)
    assert cb.main([str(base), str(head)]) == 2
    assert "::error::" in capsys.readouterr().out


@pytest.mark.unit
def test_k_expression_drops_parameters_and_joins_with_or(tmp_path: Path) -> None:
    base = _report(tmp_path / "b.json", {"a[x,y]": 1.0, "a[z]": 1.0, "b": 1.0})
    head = _report(tmp_path / "h.json", {"a[x,y]": 2.0, "a[z]": 2.0, "b": 2.0})
    k = tmp_path / "k.txt"
    assert cb.main([str(base), str(head), "--k-out", str(k)]) == 1
    assert k.read_text() == "a or b"


@pytest.mark.unit
def test_every_suite_benchmark_is_above_the_floor(tmp_path: Path) -> None:
    """A benchmark under the floor is skipped by the gate, so it would never be compared."""
    import subprocess

    out = tmp_path / "bench.json"
    root = Path(__file__).parents[3]
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(root / "tests" / "performance" / "benchmarks"),
            f"--benchmark-json={out}",
            "-p",
            "no:cacheprovider",
            "-q",
            "-o",
            "addopts=",
        ],
        check=True,
        cwd=root,
        capture_output=True,
        # An inherited xdist worker id makes the child skip writing the benchmark json.
        env={k: v for k, v in os.environ.items() if not k.startswith("PYTEST_XDIST")},
    )
    # 2x headroom: the gate skips anything under the floor, and runners are noisy.
    too_fast = {n: m for n, m in cb.load_medians(out).items() if m < 2 * cb.DEFAULT_FLOOR}
    assert not too_fast, f"benchmarks under 2x the {cb.DEFAULT_FLOOR}s floor: {too_fast}"
