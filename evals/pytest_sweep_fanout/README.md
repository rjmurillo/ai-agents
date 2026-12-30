# pytest_sweep_fanout

Measures how many recorded `Python Tests` runs on `main` fail because one test module
repeats its most expensive work (issue #8602).

`tests/validation/test_pre_pr_covers_workflow_validators.py` runs every pre-PR gate once in
a module-scoped fixture. xdist gives the tests of a module to up to four workers, and each
worker builds its own copy of the fixture. The module then costs one to four sweeps by
chance. The duration trend gate reads the extra sweeps as a slower module, and the leg that
runs the module gets closer to the 480 s wall-time limit.

## What it measures

1. `sweep_probe.py` counts the tests that need the real sweep. A stub raises in place of the
   sweep, so the count is of behavior and not of fixture names.
2. `replay.py` keeps at most that many sweeps in each recorded run, and at most four, the
   worker count of a leg. It judges the recorded breaches again with the thresholds of the
   duration trend gate and of the leg wall-time gate.
3. The metric is the failure rate: failed runs divided by all runs. Lower is better.

The replay calls no model and reads no clock, so its noise floor is zero.

## Cases

`runs.json` was frozen on 2026-12-30, before the fix. It holds the 194 push runs of
`pytest.yml` on `main` that ended in success or failure from 2026-12-23T14:00Z to
2026-12-30T13:20Z. Each row has the leg times from the JUnit reports, the sweep times of the
module, and the breaches from the job logs. The later 97 runs are the held-out half.

The replay first checks that the unchanged fan-out reproduces the recorded result of every
run. It exits 2 when it does not.

## Limits

- The leg effect is an estimate: a dropped sweep shortens its leg by the sweep seconds
  divided by four workers. `replayed_without_leg_effect` reports the trend gate alone.
- The trend rule here leaves out the partition speed. That can only keep more breaches.
- The replay judges again only the breaches that the record holds, so a replayed run can only
  stop failing. Fewer sweeps also lower the trend baseline, and one slow sweep can then
  breach it. Run 52241570591 is such a case, so read the replayed count as one too low.
- The trend gate compares only runs with the same test IDs. The replay compares all runs.
- Five failed runs have no test report and no timing breach. They keep their recorded result.

## Run

```bash
uv run --frozen python -m evals.pytest_sweep_fanout.replay
```

Registered on 2026-12-30: this command, all 194 cases, no model, 3 repetitions per arm.
Exit code 0 is a measurement, 2 is broken data or a broken probe.
