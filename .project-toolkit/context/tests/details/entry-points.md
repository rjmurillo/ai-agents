## Entry points

- `git_hook_policy.py pytest`: on-demand `pytest --testmon`; not in pre-push (ADR-104, 2026-11-26).
- `AI_AGENTS_PYTEST_FULL_SUITE_LOCALLY=1`: the 4 local partitions, no testmon; CI runs 10 legs: `split-1`..`8`, `safe-push`, `pr-autofix`.
- `check_zero_collection_tests.py`: finds a `test_*.py` under `testpaths` collecting zero tests.
- One leg: `uv run python scripts/ci/run_pytest_partition.py --partition split-1`. All legs read one cached timings map (`split_durations_map.py`), saved on pushes to main; without it legs split by path hash. `duration_gate_check.py` (coverage) fails main on a repeat leg over 480 s; PRs and 1.5x spread warn.
