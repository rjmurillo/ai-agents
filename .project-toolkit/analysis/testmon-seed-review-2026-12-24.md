# Testmon seed review: measurements behind the ADR-104 amendment

Read 2026-12-24. Decision: `## Amendment 2026-12-24` in
`.project-toolkit/architecture/ADR-104-gate-tier-placement-and-budgets.md`.
Commands and sources: `.project-toolkit/critique/ADR-104-testmon-seed-retirement-claims-ledger.md`.

## Failure rate and cost

Measured over the 30 newest completed `main` push runs of `pytest.yml`,
`629dc45ed8` (2026-12-23) to `ae0544be06` (2026-12-24):

| Measure | Value |
|---|---|
| Runs red only because of the seed | 3 of 30 (2026-12-24) |
| Runner time spent on the seed | 1040 min, median 34.2 min per push (2026-12-24) |
| Median run length with the seed | 34.9 min (2026-12-24) |
| Median run length of the other jobs | 17.4 min (2026-12-24) |

Issue #7833 measured 9 seed-only failures in 16 runs on 2026-11-28. Why the rate
differs was not measured. Three causes are recorded: a 2 s wall-clock assert, a
growth-ratio assert under tracing, and a testmon `IndexError` on a file with no
extension (fixed by #8352 on 2026-12-23). A pull request never runs the seed, so CI exposes each cause
only on `main`.

## Use

Use of the seed was not confirmed. The newest hosted-seed download recorded in
the Claude Code and Codex transcripts on the owner's host is dated 2026-11-28
(searched 2026-12-24). The one later attempt on record, 2026-12-15, found no artifact for
its lockfile and built a local database instead. Artifacts lasted 7 days and only a
passing seed run made one, so few downloads can also mean few artifacts. Copilot transcripts and other
hosts were not searched.

Use of the command was confirmed, thinly. One full-suite run on 2026-12-18 used
`AI_AGENTS_PYTEST_FULL_SUITE_LOCALLY=1`, which does not use testmon. Local
selection has one recorded use, on 2026-12-15, and it was a measurement of
testmon: its one unscoped run stopped at the 180 s budget.

## Alternatives considered

| Option | For | Against | Outcome |
|---|---|---|---|
| Retire the hosted seed, keep the command | Removes the red class and the runner time | A cold checkout must build its own database | **Chosen** |
| Keep the seed, fix each failing test | Cold checkouts can select at once | Three causes by 2026-12-24, each exposed in CI only on `main`; no confirmed reader | Rejected |
| Keep the seed, `continue-on-error: true` | Smallest change | Hides a failure nobody reads and still spends about 34 min per push | Rejected |
| Build the seed on a nightly schedule | Pushes stay green; keeps tracing coverage | Same upkeep, a staler database, still no confirmed reader | Rejected |
| Keep only the full-suite opt-in, drop local selection | Selection has no confirmed use beyond a measurement | Removes the default mode of a documented command, a second decision with its own evidence; it costs CI nothing | Rejected here; the Re-evaluation Trigger covers it |
| Also remove the command, as the trigger said | Deletes the most code | The full-suite opt-in had a use on 2026-12-18; local selection costs CI nothing | Rejected; see the new trigger |
