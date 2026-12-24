## Entry points

- `git_hook_policy.py pytest`: on-demand `pytest --testmon`; not in pre-push (ADR-104, 2026-11-26).
- `AI_AGENTS_PYTEST_FULL_SUITE_LOCALLY=1`: the 4 local partitions, no testmon; CI runs 8 legs: `split-1`..`6`, `safe-push`, `pr-autofix`.
- `check_zero_collection_tests.py`: finds a `test_*.py` under `testpaths` collecting zero tests.
- One leg: `uv run python scripts/ci/run_pytest_partition.py --partition split-1`. Timings come from the Actions cache (`pytest-split-durations-`), saved on pushes to main; `split_durations_map.py` gives every leg of a run the same map and fails coverage if they differ; without a map legs split by path hash. `duration_gate_check.py` (coverage) fails main on a repeat leg over 480 s; PRs and 1.5x spread warn.
