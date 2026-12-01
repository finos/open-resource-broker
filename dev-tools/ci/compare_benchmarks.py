#!/usr/bin/env python3
"""Compare two pytest-benchmark JSON reports and flag tests that slowed down.

Usage: compare_benchmarks.py BASE.json HEAD.json [--ratio 1.5] [--offenders-out FILE]

Exit codes: 0 no regression (or no base report to compare with), 1 regression.
Offending test names are written one per line to --offenders-out so the caller
can rerun just those tests.
"""

import argparse
import json
import os
import sys
from pathlib import Path

DEFAULT_RATIO = 1.5


def load_medians(path: Path) -> dict[str, float]:
    data = json.loads(path.read_text())
    return {b["name"]: b["stats"]["median"] for b in data["benchmarks"]}


def find_regressions(
    base: dict[str, float], head: dict[str, float], ratio: float
) -> list[tuple[str, float, float]]:
    return [
        (name, base[name], median)
        for name, median in sorted(head.items())
        if name in base and base[name] > 0 and median / base[name] > ratio
    ]


def _summary(lines: list[str]) -> None:
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if target:
        with open(target, "a") as fh:
            fh.write("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("head", type=Path)
    parser.add_argument("--ratio", type=float, default=DEFAULT_RATIO)
    parser.add_argument("--offenders-out", type=Path)
    args = parser.parse_args(argv)

    if not args.base.is_file():
        msg = f"no base benchmark report ({args.base}); regression check skipped"
        print(f"::warning::{msg}")
        _summary(["### Benchmark comparison", f"Neutral: {msg}."])
        return 0

    base, head = load_medians(args.base), load_medians(args.head)
    regressions = find_regressions(base, head, args.ratio)
    if args.offenders_out:
        args.offenders_out.write_text("".join(f"{name}\n" for name, _, _ in regressions))

    lines = [
        "### Benchmark comparison (median, head vs base)",
        "",
        "| test | base | head | ratio |",
        "|---|---|---|---|",
    ]
    for name, median in sorted(head.items()):
        if name in base and base[name] > 0:
            lines.append(
                f"| {name} | {base[name]:.3e} | {median:.3e} | {median / base[name]:.2f} |"
            )
    _summary(lines)

    for name, b, h in regressions:
        print(f"::error::{name} is {h / b:.2f}x slower than base (limit {args.ratio}x)")
    return 1 if regressions else 0


if __name__ == "__main__":
    sys.exit(main())
