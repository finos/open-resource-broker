#!/usr/bin/env python3
"""Compare two pytest-benchmark JSON reports and flag tests that slowed down.

Usage: compare_benchmarks.py BASE.json HEAD.json [--ratio 1.5] [--floor 5e-05]
       [--offenders-out FILE] [--k-out FILE]

Exit codes: 0 no regression (or no usable base report to compare with),
1 regression, 2 the head report is missing or malformed.
Tests whose base median is under --floor seconds are skipped: on a shared
runner their ratio is noise. Offending test names are written one per line to
--offenders-out, and a pytest -k expression selecting them to --k-out, so the
caller can rerun just those tests.
"""

import argparse
import json
import os
import sys
from pathlib import Path

DEFAULT_RATIO = 1.5
# Medians under 50 microseconds jitter by more than the ratio on shared runners.
DEFAULT_FLOOR = 50e-6


def load_medians(path: Path) -> dict[str, float]:
    """Return {test name: median seconds} from a pytest-benchmark JSON report."""
    data = json.loads(path.read_text())
    return {b["name"]: b["stats"]["median"] for b in data["benchmarks"]}


def k_expression(names: list[str]) -> str:
    """Build a -k expression from test names; parametrisation suffixes are dropped.

    Function names are identifiers, so the result needs no quoting or escaping.
    """
    return " or ".join(sorted({name.split("[", 1)[0] for name in names}))


def find_regressions(
    base: dict[str, float], head: dict[str, float], ratio: float, floor: float = 0.0
) -> list[tuple[str, float, float]]:
    """Return (name, base, head) for tests whose head median exceeds base by more than ratio."""
    return [
        (name, base[name], median)
        for name, median in sorted(head.items())
        if name in base and base[name] > 0 and base[name] >= floor and median / base[name] > ratio
    ]


def _summary(lines: list[str]) -> None:
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if target:
        with open(target, "a") as fh:
            fh.write("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    """Compare the reports and return the process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("head", type=Path)
    parser.add_argument("--ratio", type=float, default=DEFAULT_RATIO)
    parser.add_argument("--floor", type=float, default=DEFAULT_FLOOR)
    parser.add_argument("--offenders-out", type=Path)
    parser.add_argument("--k-out", type=Path)
    args = parser.parse_args(argv)

    if not args.base.is_file():
        msg = f"no base benchmark report ({args.base}); regression check skipped"
        print(f"::warning::{msg}")  # noqa: T201 CLI output
        _summary(["### Benchmark comparison", f"Neutral: {msg}."])
        return 0

    try:
        head = load_medians(args.head)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"::error::cannot read head benchmark report {args.head}: {exc!r}")  # noqa: T201 CLI output
        return 2
    if not head:
        print(f"::error::head benchmark report {args.head} has no benchmarks")  # noqa: T201 CLI output
        return 2
    try:
        base = load_medians(args.base)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        base = {}
        print(f"::warning::unusable base benchmark report ({exc!r})")  # noqa: T201 CLI output
    if not base:
        msg = "base benchmark report has no benchmarks; regression check skipped"
        print(f"::warning::{msg}")  # noqa: T201 CLI output
        _summary(["### Benchmark comparison", f"Neutral: {msg}."])
        return 0

    regressions = find_regressions(base, head, args.ratio, args.floor)
    names = [name for name, _, _ in regressions]
    if args.offenders_out:
        args.offenders_out.write_text("".join(f"{name}\n" for name in names))
    if args.k_out:
        args.k_out.write_text(k_expression(names))

    lines = [
        "### Benchmark comparison (median, head vs base)",
        "",
        "| test | base | head | ratio |",
        "|---|---|---|---|",
    ]
    for name, median in sorted(head.items()):
        if name in base and base[name] >= max(args.floor, 1e-300):
            lines.append(
                f"| {name} | {base[name]:.3e} | {median:.3e} | {median / base[name]:.2f} |"
            )
    _summary(lines)

    for name, b, h in regressions:
        print(f"::error::{name} is {h / b:.2f}x slower than base (limit {args.ratio}x)")  # noqa: T201 CLI output
    return 1 if regressions else 0


if __name__ == "__main__":
    sys.exit(main())
