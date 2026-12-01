# Performance benchmarks

Request aggregate benchmarks live in `tests/performance/benchmarks` and use
`pytest-benchmark`. They are in-memory and need no network or cloud access.

Run them locally:

```bash
make ci-benchmarks
```

This writes `benchmark.json` in the repository root. `BENCH_JSON=<file>` changes
the output path and `BENCH_K="<expression>"` selects tests with a pytest `-k`
expression.

## Regression check on pull requests

The `Performance Benchmarks` job runs on pull requests and is part of the
`CI Passed` gate. It runs the benchmarks on the pull request, swaps `src/orb`
for the version at the base commit, runs them again on the same runner, and
compares the median of each test. A test more than 1.5 times slower than on the
base fails the job.

Only tracked code in `src/orb` is swapped. The editable-install metadata in
`src/` is left alone, and the pull request code is restored afterwards.

Behaviour to know about:

- The base-commit rerun replaces a stored baseline. Both runs use the same
  machine and load, so the baseline cannot go stale and there is no update step.
- Nothing to update; to change the threshold, change `DEFAULT_RATIO` in
  `dev-tools/ci/compare_benchmarks.py`. The threshold is 1.5 times the base
  median.
- Tests whose base median is under 50 microseconds are not compared: on a
  shared runner their ratio is noise. To change that floor, change
  `DEFAULT_FLOOR` in the same file.
- A test slower than the ratio is re-run on both commits (only those tests)
  before the job fails. A pull request with a real slowdown therefore costs the
  two full runs plus two short reruns of the slow tests.
- If the base commit cannot run the benchmarks (for example they use an API the
  base does not have), or its report is empty or unreadable, the comparison is
  neutral: the job logs a `::warning::`,
  writes the reason to the step summary and passes.
- A head report that is missing, empty or unreadable fails the job; it is not
  treated as a slowdown.
- The job has a 30 minute timeout. A timeout counts as a failure and blocks the
  gate.
- On push and merge queue runs the job is skipped, which the gate allows.

Reports are uploaded as the `benchmark-report` artifact.
