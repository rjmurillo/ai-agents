# Plugin eval C2: baseline and hill climb report

Plan: `.project-toolkit/plans/PLAN-plugin-eval-migration.md`, task C2.7. Branch `t3/hillclimb-eval-integration`. All passes ran on 2026-12-01 with `claude-sonnet-5-5`, judge `haiku`, through `evals/skills/run.py` with `--scaffold --allow-tools Bash Write Edit --disallow-tools Agent`.

## Outcome

No skill edit is kept. One candidate reached the gate and `plugin-gate --mode hillclimb` rejected it (`REJECT_NOISE`). The owner chose to stop paid passes after it (D12, option A). This branch spent $153.014012 of the $260 budget (the `cumulative_usd` of `cand1-github` before the merge of origin/main). After the merge, the shared `evals/skills/ledger.jsonl` ends at $153.249474: main added 4 lines from another session (`agent-probe`, `agents-trust-1`, `agents-qa-smoke-1`, `agents-qa-name-probe`, $0.235463 together).

## Cost by stage

From a `python3 -c` sum over the 41 ledger lines this branch wrote before the merge (the 4 lines from main are not in this table):

| Stage | Kind | USD | Ledger lines |
|---|---|---|---|
| 0 | trust (smoke, schema, scaffold probes) | 9.391163 | `c1-probe-1` to `stability-1` |
| 1 | trust (C2.2 pilots and forced probes) | 31.139677 | `pilot-c2a` to `probe-c2h2` |
| 1 | baseline | 95.908903 | `base-c24-*` (10), `base-c24b-*` (5) |
| 1 | candidate | 16.574268 | `hc1-screen1`, `cand1-github` |
| | **Total** | **153.014012** | |

Correction: `base-c24b-build` is labeled `baseline`, but it ran on the candidate 1 descriptions. A proposer regenerated `src/claude` while the sample ran, and `run.py` copies the live tree when each pass starts. Read it as a candidate pass for `build` ($6.971928). It is not a second baseline sample.

## Baseline (C2.4)

Each skill has 8 train (`c2-*`) and 4 sel (`c2h-*`) gated cases, 3 runs, both arms (`base-c24-<skill>`, 72 runs each). Means of the per-case mean score. "Loaded" counts runs with a `Skill` call for the skill.

| Skill | Train with | Train without | Sel with | Sel without | Train loaded (with arm) |
|---|---|---|---|---|---|
| ship | 0.77 | 0.53 | 0.96 | 0.73 | 10/24 |
| security-scan | 0.87 | 0.50 | 0.98 | 0.47 | 15/24 |
| github | 0.42 | 0.44 | 0.62 | 0.46 | 0/24 |
| adr-generator | 0.92 | 0.69 | 0.61 | 0.47 | 21/24 |
| adr-review | 0.42 | 0.36 | 0.58 | 0.50 | 6/24 |
| pr-comment-responder | 0.68 | 0.57 | 0.39 | 0.39 | 5/24 |
| spec | 0.60 | 0.46 | 0.67 | 0.57 | 9/24 |
| autoplan | 0.69 | 0.54 | 0.59 | 0.48 | 0/24 |
| build | 0.44 | 0.40 | 0.69 | 0.71 | 0/24 |
| review | 0.66 | 0.43 | 0.69 | 0.42 | 7/24 |

The without arm never loaded a skill, except `review` sel (3/12).

## Noise floors

`skillopt trust floor` on `base-c24-<skill>` against `base-c24b-<skill>`, 12 gated pairs, m = 4 sel cases:

| Skill | Floor | s |
|---|---|---|
| github | 0.25 | 0.000 |
| autoplan | 0.25 | 0.096 |
| spec | 0.25 | 0.096 |
| pr-comment-responder | 0.330 | 0.300 |
| build | not valid: its second sample ran on the candidate | |

`noise_floor` sets the floor to `max(t * s / sqrt(m), 1/m)`, so with m = 4 no floor is below 0.25. A candidate must raise the sel mean by more than one whole case passing on every run.

## Gate self-check

Each baseline gated against itself (`plugin-gate`, same file as baseline and candidate):

- `regress`: 7 of 10 skills return `REJECT_FLAKE` (ship, adr-review, pr-comment-responder, spec, autoplan, build, review). A case that both passes and fails across 3 runs, with a fail rate above 0.4, blocks the gate even with no edit.
- `hillclimb`: adr-review, autoplan, and review return `REJECT_FLAKE` from sel flake; the other 7 return `REJECT_NOISE` (no gain, as expected).

## Candidates (C2.6)

Candidate 1: a proposer that read train evidence only rewrote the `description` of github, build, autoplan, pr-comment-responder, and spec (904 to 858 characters, the description budget passed for all roots).

Train screen `hc1-screen1` (with arm only, 3 runs) and `base-c24b-build`:

| Skill | Train with, baselines | Train with, candidate 1 | Loaded, candidate 1 | Decision |
|---|---|---|---|---|
| github | 0.42, 0.44 | 0.70 | 14/24 | to sel pass |
| autoplan | 0.69, 0.67 | 0.71 | 0/24 | dropped |
| spec | 0.60, 0.62 | 0.60 | 8/24 | dropped |
| pr-comment-responder | 0.68, 0.65 | 0.70 | 5/24 | dropped |
| build | 0.44 | 0.39 | 0/24 | dropped |

Sel pass `cand1-github` (github description only, sel consultation 1 of 5): train with 0.71 (loaded 15/24); sel with 0.62 (loaded 3/12), equal to the baseline. `plugin-gate --mode hillclimb` returned `REJECT_NOISE`, sel gain 0 against floor 0.25. `--mode regress` returned `REJECT_FLAKE` (1 train case). The edit was reverted.

## Kept and rejected edits

| Skill | Edit | Result |
|---|---|---|
| github | description | rejected by the gate (`cand1-github`) |
| autoplan, spec, pr-comment-responder, build | description | dropped at the train screen |
| ship, security-scan, adr-generator, adr-review, review | none | not attempted |

No `SKILL.md` changed on this branch, so no receipt was written.

## NOT RUN

- Stage 1 baseline of the 145 converted `context` cases and the 12 `push-pr` cases (D10). Estimated about $80 at 3 runs, both arms.
- Second baseline samples for ship, security-scan, adr-generator, adr-review, and review, so these 5 have no noise floor.
- A clean second sample for build.
- Body-text candidates (D12 option B) and larger sel sets (D12 option C).

## Findings for the owner

1. With m = 4 sel cases, the floor is at least 0.25. That is one whole case passing on every run, so only an edit that flips a sel case outright can pass. Growing sel to 8 cases drops the minimum to 0.125 (D12 option C).
2. A train gain did not carry over: github went from 0.42 to 0.71 on train, and sel did not move. The proposer sees train prompts only, so its description fit their phrasing.
3. The flake rule rejects 7 of 10 unchanged baselines in `regress` mode. With 3 runs, one mixed case is enough. The rule needs more runs or a baseline-relative test before it can gate edits on these skills.
4. `run.py` copies the live working tree. Editing `src/claude` or `templates` while a pass may start contaminates that pass (`base-c24b-build`).
5. Description edits alone did not raise skill loading for build, autoplan, spec, or pr-comment-responder.
