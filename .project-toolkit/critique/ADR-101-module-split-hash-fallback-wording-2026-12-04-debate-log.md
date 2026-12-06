# ADR Debate Log: ADR-101 cold-cache clause after own-module split collection

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus
- **Final Status**: unchanged
- **Scope**: one clause in the `pytest-split durations cache` row of `ADR-101-enforcement-planes.md` (line 433), plus a `citation-freshness: ignore` marker on the `lefthook.yml:222-223` row (line 431), added after round 1 (see Citation exception).
- **Panel**: reduced panel, architect and critic. The edit changes no executable enforcement. Each seat ran as a separate agent with a read-only brief.

The branch changes `scripts/ci/pytest_module_split.py`: a module with no recorded duration goes to the leg that `hashed_leg` picks (a sha256 of its path, modulo the leg count). With a cold or evicted durations cache, every module takes that path. The row said such a cache "makes the legs split evenly by test count". The edit says it "places each test module on the leg its path hash picks".

## Round 1

| Agent | Position |
|-------|----------|
| architect | Accepted. With no map, `load_durations` returns an empty map, `costs` and `homes` are empty, and `leg_of` returns `hashed_leg` for every module. The `::warning` in `run_pytest_partition.py` still prints and already says "path hash". No decision, status, requirement, or enforcement rule changes; the 480 s leg gate and the Medium rating stay. |
| critic | Accepted. Every leg hashes the same path with the same leg count, and `pytest_ignore_collect` and `pytest_collection_modifyitems` both use `leg_of`, so each module lands on exactly one leg. "Latency risk, not a correctness risk" still holds. |

## Note

The architect found that the same row's claim "pytest-split assigns every collected test to exactly one group" was already inaccurate on `origin/main`: the module-split plugin has made that assignment since commit `4882837a9` (2026-10-23, #6853). This edit does not repair older drift; the pull request body lists it for a separate fix.

## Citation exception

The citation freshness gate also checks rows within three lines of an edit (`_lines_beside_edits`, radius 3), so this edit made it check the `lefthook.yml:222-223` row (line 431). That citation was already stale when commit `efd148e89` (2026-09-22) added it: lines 222-223 there are the `agents-write-targets` step, not a `skip:` / `- merge` pair, and `lefthook.yml` now has several such pairs. The intended pair is unknown, so the row gets the gate's documented `citation-freshness: ignore` marker with that reason, and the pull request body lists it for a separate fix.

## Decision

Accepted. Apply the one-clause edit. No ADR requirement, status, or enforcement behavior changes.
