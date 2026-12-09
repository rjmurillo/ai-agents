# Plain-task description probe: plan, written before any probe run

Written 2026-12-07, before the first probe run. Phase 2, option A of the activation work (Refs #7914). The diagnosis (`../skill-activation-diagnosis-h1-2026-12-07/report.md`) found that one rewritten `build` description fired 0 of 5. This probe tests a rewrite of three descriptions together: `autoplan`, `build`, and `test`.

## Change under test

| Skill | Main `e166159954` (2026-12-07) | Candidate |
|---|---|---|
| `autoplan` | Route any request to the right skill, command, or agent chain. Use for `/autoplan`, `do it`, `handle it`, or a request that names no skill. Do NOT use when the user names a skill. | Route any request, including a bug report or issue to fix, to the right skill. Use first for `/autoplan`, `do it`, `handle it`, or a request that names no skill. Not when the user names a skill. |
| `build` | Implement a planned change in test-first vertical slices. Use for `build this` or `write the code for this task` after plan. Not deciding scope (use spec) or review (use review). | Fix a bug or GitHub issue, or build a planned change: reproduce with a failing test, fix, prove. Use first for a code fix, `build this`, or `write the code for this task`. Not scope (use spec). |
| `test` | Prove a change works in six gates, check style (.editorconfig, CRLF), or obey a failing linter. After build. Not first tests (use build) or a PR (use ship). | Prove a code fix or change works: run the tests, six gates, style (.editorconfig, CRLF), or obey a failing linter. Use after an edit, before you stop. Not first tests (use build) or a PR (use ship). |

Lengths 194, 193, 198 chars (per-skill cap 200). The three add 72 chars in total. The `src/claude/skills` root has 327 chars of headroom under `max_total_chars` (15,185 of 15,512). No budget value changes.

## Fixed inputs

- Tasks: the same 5 ids as the diagnosis probes: `astropy__astropy-14365`, `astropy__astropy-7606`, `django__django-11066`, `django__django-11179`, `django__django-12262`. One run per task per arm.
- Client and model: Claude Code 2.1.337, `claude-sonnet-5-5`, `--effort high`, the package A prompt, $8 budget per run.
- Runner: the package A runner with one fix. The runner sets `HOME` for Claude, which hid the rootless podman store, so in package A every agent `docker exec` failed. The fix sets `CONTAINERS_STORAGE_CONF` to a file that pins the store. Checked on 2026-12-07 with one container: `docker exec` exit 125 without the fix, exit 0 with it. All three arms use the fixed runner.
- Served model: a run counts only when every assistant message is from `claude-sonnet-5-5`. Another served model makes the run invalid; it reruns once.

## Arms

1. `p2-base`: no plugin.
2. `p2-toolkit`: `src/claude` at main `e166159954`, unchanged.
3. `p2-desc3`: the same tree with the three candidate descriptions.

## How each outcome is read

Activation: a `Skill` call from `claude-sonnet-5-5` before the first change.

- `p2-desc3` at 0 of 5: the rewrite does not fire a skill. No description PR. The result is reported.
- `p2-desc3` at 1 of 5 or more: the rewrite goes to the routing eval (`evals/skill-description-routing/`, gates G1 to G4, as its README states) before a PR opens.
- `p2-toolkit` above 0 of 5: the fixed runner alone changed activation. Reported, and the `p2-desc3` count is read against it.

All three arms are graded with swebench 5.0.2. The report gives resolved, turns, and tokens per task. Five tasks give no pass-rate estimate. Cost is reported, not gated, here.
