# CI speed and test value assessment (2026-12-04)

Observe-only baseline of the build, CI, and test suite, with a plan of action.

This is not a Lodestone Tier-1 Factory Readiness Assessment. The requested rubric (`gim-home/lodestone`, `.github/skills/lodestone-shape-assess/SKILL.md` and `docs/shaping/ONE-LINER.md`) returned HTTP 404 to the `rjmurillo` account on 2026-12-04, no local clone or `lodestone` CLI exists, and the owner chose to proceed with this substitute (decision D1, 2026-12-04). Its scores and section names are not used here.

## Baseline

### Pull request CI, 15 merged PRs

Source: GitHub Actions runs for the head SHA of PRs #7993 to #8014, `pull_request` event, measured 2026-12-04.

| Measure | Median |
|---|---|
| Workflow runs per PR head | 35 (range 35 to 43) |
| Wall time, first run created to last run done | 13.8 min |
| Wall time of `Python Tests` | 11.0 min |
| Runner-minutes per PR head (sum of job run times) | 91.0 |

Per job, queue time was 20 to 59 s, checkout about 11 s, and `Setup code environment` 12 to 35 s (run 47377186085, 2026-12-04). That fixed cost repeats in each of the 35 workflows.

### Test suite

Source: JUnit artifacts of main run 47361665732, commit `a8f2b1bbc`, 2026-12-04.

- 84,963 tests ran in 6 split legs plus 2 dedicated legs. Summed test time: 5,237 s.
- 649 tests (0.8%) took over 1 s each and 3,107 s together (59% of the sum).
- 64,811 tests took under 10 ms each.
- Slowest five: `test_narrowed_collection_matches_whole_tree` 131.9 s, `test_the_probe_matches_an_unprobed_scan_over_the_whole_corpus` 130.6 s, `test_node_dump_never_answers_for_a_freed_nodes_replacement` 80.8 s, `test_ic_comment_only_change_survives` 76.1 s, `test_inert_control_survives[inert-control ci-runner-path]` 51.3 s. Each scans the whole tree or runs a mutation harness.

### Root cause 1: every split leg collected the whole pool

On run 47361665732 (2026-12-04), split-5 printed its partition line at 15:10:25 and started its first test at 15:13:10. Its pytest session took 525 s, so 165 s (31%) went to collection. Each of the 4 xdist workers on each of the 6 legs imported and collected the whole pool, then `scripts/ci/pytest_module_split.py` deselected five sixths of it. (A local `--collect-only` of the pool at `49eef33d6` lists 84,993 tests; the 84,963 above are the tests that ran at `a8f2b1bbc`.)

Surgical fix: skip another leg's test files in `pytest_ignore_collect`, before import. It is on branch `perf/pytest-split-collect-own-modules`, in review. A local `--collect-only` of group 5 with the merged CI durations map took 23.9 s before and 12.2 s after (2026-12-04). If CI scales the same way, collection falls from 165 s to about 84 s per leg; the pull request run gives the measured figure.

### Root cause 2: no check on what a test proves

Source: `uv run python scripts/ci/assertion_quality_ratchet.py --report` over `tests/` at commit `49eef33d6`, 2026-12-04, 53,585 test functions in 2,825 modules.

| Shape | Count at `49eef33d6` | After this change |
|---|---|---|
| No assertion and no assertion call | 451 | 451 |
| Assert on literals only | 0 | 0 |
| Only `Mock.assert_called*` checks | 16 | 16 |
| Same body (docstring excluded), decorators, and arguments as a test in the same scope | 23 | 9 |

Surgical fix: `scripts/ci/assertion_quality_ratchet.py` counts each shape and blocks growth in the required `Check whole-tree count ratchets (blocking)` job. The 14 copies whose body and docstring both matched are deleted. Proof: the 12 changed test files ran serially, at `49eef33d6` and on this branch, with `pytest -p no:randomly -p no:xdist --cov --cov-branch`, and the two coverage databases have identical arc sets over the measured source (`.claude`, `src/claude`, `scripts`): 45,650 arcs, 0 lost, 0 gained. The 9 copies that differ only in their docstring stay counted: several carry a name that claims a case their body does not test, and one may depend on test order.

## What 100x can mean here

- **Required CI, hosted runners.** Queue, checkout, and setup cost 45 to 105 s per job before any work. The floor for `Python Tests` is about 2 min against 11.0 min now, so about 5x is the ceiling without self-hosted runners or a warm cache of the environment.
- **Local feedback loop.** `.project-toolkit/analysis/testmon-prepush-measurements.md` records a cold lefthook pre-push run of 575 s and a warm one of 7.78 s with nothing changed: 74x. That is the ceiling for an unchanged tree, not a typical push: a push that changes code also runs the tests that depend on it, and no measurement here gives that typical figure.
- **CI selection.** ADR-101 removed CI test selection on 2026-10-08 (PR #6241): a selector that the pull request can edit can let it skip the tests that would catch it. The owner chose to keep full partitions as the merge gate and add selection only as advisory PR feedback (decision D2, 2026-12-04).

## Plan of action

Do now:

1. Assertion quality ratchet and duplicate deletion. This PR.
2. Collect only each leg's modules (root cause 1). Estimate from the local measurement above: about 80 s less per split leg.
3. Advisory testmon job on pull requests. It restores the main testmon database and runs only affected tests, as a fast signal. It is not a required check (D2).

Later:

4. Slow-test surgery. The five tests above cost 471 s. Each repeats a whole-tree scan that a count ratchet or a CI step already runs. Replace each with a small fixture tree, or move it to the push-to-main run.
5. Workflow consolidation. 35 workflows per PR each pay queue, checkout, and setup. Merge the path-filtered validators that only run Python scripts into one job: 91 runner-minutes per PR is mostly fixed cost.
6. Work down the 451 no-assertion tests and the 9 docstring-only duplicates. Each one either gets an assertion on behavior or is deleted with a coverage diff that shows no lost arc.
