# Performance benchmarks

Request aggregate benchmarks live in `tests/performance/benchmarks` and use
`pytest-benchmark`. They are in-memory and need no network or cloud access.

Run them locally:

```bash
make ci-benchmarks
```

This writes `benchmark.json` in the repository root. On pull requests the
`Performance Benchmarks (report-only)` job runs the same target and uploads the
file as the `benchmark-report` artifact. The job never blocks a merge.

There is no committed baseline and no regression threshold yet: timings from
different machines are not comparable. A baseline generated on CI runners and a
comparison step can be added once enough CI reports exist.
