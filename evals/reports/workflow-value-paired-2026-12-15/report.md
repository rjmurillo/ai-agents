# Workflow value: toolkit against base on daily non-bug-fix tasks

Protocol frozen at commit 110cf2e144. Arm commit e5aa2497f9. Date 2026-12-15.

## Coverage

Coverage: 1750 of 1750 expected slots are filled; 0 of them are void at the attempt limit and count as not accepted. (at 110cf2e144, 2026-12-15)

<!-- # taste-lint: ignore file-size, the per-task tables of both harnesses and all 7 arms stay in one report. -->

## Summary

The release gate is not met. No track shows a toolkit win on cost per accepted outcome, on either harness. v0.7.0 stays a draft: the brief for this run keeps the release in draft until one track or more shows a toolkit win.

- Claude Code (`claude-sonnet-5-5`): the toolkit ties with base on all 5 tracks, at 1.29 to 1.32 times the tokens for each accepted outcome.
- Codex (`gpt-6.2-sol`): the toolkit loses to base on all 5 tracks, at 1.90 to 5.11 times the tokens for each accepted outcome.
- `judgment` tasks: the toolkit ties on Claude Code (ratio 1.299) and loses on Codex (ratio 2.162). `procedure` tasks: it ties on Claude Code (1.311) and loses on Codex (3.439). There is no `procedure` win and no `judgment` win.
- Lean arm (Claude Code only): ties with base on all 5 tracks, at 1.06 to 1.10 times the tokens.
- The A/A control holds on both harnesses. Each of the 10 A/A cells has a reading inside the band (0.6, 1.667): 0.966 to 0.983 on Claude Code and 0.986 to 1.118 on Codex.

Verdict for each workflow track, toolkit against base:

| Track | Harness | Base: tokens per accepted outcome | Toolkit: tokens per accepted outcome | Ratio | Verdict |
|---|---|---|---|---|---|
| `babysit-pr` | Claude Code | 8,944,285 / 50 = 178,886 | 11,828,214 / 50 = 236,564 | 1.322 | toolkit ties |
| `plan-feature` | Claude Code | 4,996,610 / 36 = 138,795 | 6,664,572 / 37 = 180,124 | 1.298 | toolkit ties |
| `respond-review-comments` | Claude Code | 7,954,250 / 49 = 162,332 | 10,415,183 / 49 = 212,555 | 1.309 | toolkit ties |
| `review-pr` | Claude Code | 6,309,085 / 48 = 131,439 | 8,322,535 / 49 = 169,848 | 1.292 | toolkit ties |
| `triage-pr-comments` | Claude Code | 4,933,216 / 50 = 98,664 | 6,360,321 / 50 = 127,206 | 1.289 | toolkit ties |
| `babysit-pr` | Codex | 6,641,273 / 49 = 135,536 | 15,627,368 / 47 = 332,497 | 2.453 | toolkit loses |
| `plan-feature` | Codex | 3,763,330 / 30 = 125,444 | 19,243,723 / 30 = 641,457 | 5.113 | toolkit loses |
| `respond-review-comments` | Codex | 7,867,468 / 50 = 157,349 | 14,953,520 / 50 = 299,070 | 1.901 | toolkit loses |
| `review-pr` | Codex | 4,230,238 / 50 = 84,605 | 12,319,645 / 50 = 246,393 | 2.912 | toolkit loses |
| `triage-pr-comments` | Codex | 4,288,948 / 50 = 85,779 | 8,151,789 / 50 = 163,036 | 1.901 | toolkit loses |

What the counts show (2026-12-15, freeze commit `110cf2e144`):

- The toolkit changed cost and did not change acceptance. Accepted outcomes on Claude Code: 233 of 250 for base and 235 of 250 for the toolkit. On Codex: 229 of 250 for base and 227 of 250 for the toolkit.
- On Claude Code the toolkit arm started a skill in 1 of 250 runs and the lean arm in 0 of 250. The toolkit arm still used 1.32 times the tokens of base (43,590,825 against 33,137,446).
- On Codex the toolkit arm read a skill file in 239 of 250 runs and used 2.62 times the tokens of base (70,296,045 against 26,791,257). 81 of its 250 runs started subagent threads.
- Corrections by type do not separate the arms. On Claude Code no arm has a `procedure-fix` correction, and the `technical-or-system-decision` count is 17 for base and 15 for the toolkit. On Codex the toolkit has 3 `procedure-fix` corrections against 1 for base, and both have 20 `technical-or-system-decision` corrections. The toolkit did not remove `procedure-fix` corrections.
- `plan-feature` is the one track far below the ceiling. Its 7 cells hold 30 to 38 accepted outcomes of 50, and each cell of the other 4 tracks holds 47 to 50. Accepted outcomes there: 36 and 37 of 50 on Claude Code (base, toolkit), and 30 and 30 of 50 on Codex. Two fixtures carry the shortfall on every arm. `ratelimit` has 0 accepted outcomes in 70 scored `plan-feature` runs. `semverx` has 26 of 40 on Claude Code and 0 of 30 on Codex. The other 3 fixtures have 210 of 210. (2026-12-15)

Activation on Claude Code is near zero on these prompts. The 250 toolkit runs hold 1 `Skill` call, 0 skill file reads, 0 reference reads, and 0 agent calls, and the 250 lean runs hold none of them (2026-12-15). The capture does record such calls on the same arm: the chain probe below shows 19 accepted `Skill` calls in 12 toolkit runs that start a skill by name. This agrees with the record `.serena/memories/decision-a-skill-only-routing-eval-does-not-predict-activation-on-a-plain-task.md`, which reports no `Skill` call from the Sonnet model on plain coding tasks, and it extends that observation to review and pull request work.

## Verdict per workflow track

### toolkit against base

| Track | claude | codex |
|---|---|---|
| babysit-pr | toolkit ties (ratio 1.322) | toolkit loses (ratio 2.453) |
| plan-feature | toolkit ties (ratio 1.298) | toolkit loses (ratio 5.113) |
| respond-review-comments | toolkit ties (ratio 1.309) | toolkit loses (ratio 1.901) |
| review-pr | toolkit ties (ratio 1.292) | toolkit loses (ratio 2.912) |
| triage-pr-comments | toolkit ties (ratio 1.289) | toolkit loses (ratio 1.901) |

### lean against base

| Track | claude |
|---|---|
| babysit-pr | lean ties (ratio 1.097) |
| plan-feature | lean ties (ratio 1.100) |
| respond-review-comments | lean ties (ratio 1.101) |
| review-pr | lean ties (ratio 1.101) |
| triage-pr-comments | lean ties (ratio 1.064) |

## Verdict per task tag

Each scored task carries one tag, registered in `splits.json` before the scored runs:

- `procedure`: The toolkit restates a codifiable best practice the base model can already follow. Tasks with this tag: babysit-pr (5), plan-feature (5).
- `judgment`: The toolkit supplies when, why, or which: a selection or a decision in context. Tasks with this tag: respond-review-comments (5), review-pr (5), triage-pr-comments (5).

Two raters tagged every task. They gave the same tag to 22 tasks out of 25. Each difference has a written resolution in `splits.json`.

Reading rule: a toolkit win on `procedure` tasks is weak evidence for the release, because the base model absorbs that value. A win on `judgment` tasks is the release-grade evidence. The release gate line below comes from the `judgment` split.

### toolkit against base, by task tag

| Task tag | claude | codex |
|---|---|---|
| judgment | toolkit ties (ratio 1.299) | toolkit loses (ratio 2.162) |
| procedure | toolkit ties (ratio 1.311) | toolkit loses (ratio 3.439) |

### lean against base, by task tag

| Task tag | claude |
|---|---|
| judgment | lean ties (ratio 1.093) |
| procedure | lean ties (ratio 1.094) |

Release gate: not met. The toolkit arm wins on neither `judgment` nor `procedure` tasks. It loses on `judgment` tasks on codex. The `judgment` tracks by harness: claude (respond-review-comments ties, respond-review-comments (lean) ties, review-pr ties, review-pr (lean) ties, triage-pr-comments ties, triage-pr-comments (lean) ties); codex (respond-review-comments loses, review-pr loses, triage-pr-comments loses). Under the second rater's tags the `judgment` reading is claude ties; codex loses.

### claude: cost per accepted outcome, by task tag

| Task tag | Arm | Runs | Accepted | Tokens / accepted = tokens per accepted outcome | Ratio to base | Reading | CLI dollars per accepted outcome | Dollar ratio to base | Runs with a skill start | Rework items | Seconds | Runs with no usage record |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| judgment | base | 150 | 147 | 19,196,551 / 147 = 130,589 | 1.000 | baseline | $10.23 / 147 = $0.070 | 1.000 | 0 of 150 | 3 | 3,059 | 0 |
| judgment | toolkit | 150 | 148 | 25,098,039 / 148 = 169,581 | 1.299 | ties | $13.49 / 148 = $0.091 | 1.310 | 1 of 150 | 2 | 3,260 | 0 |
| judgment | lean | 150 | 150 | 21,415,925 / 150 = 142,773 | 1.093 | ties | $11.46 / 150 = $0.076 | 1.098 | 0 of 150 | 0 | 3,199 | 0 |
| judgment | aa | 150 | 149 | 19,012,367 / 149 = 127,600 | 0.977 | ties | $10.21 / 149 = $0.069 | 0.985 | 0 of 150 | 1 | 3,135 | 0 |
| procedure | base | 100 | 86 | 13,940,895 / 86 = 162,103 | 1.000 | baseline | $7.91 / 86 = $0.092 | 1.000 | 0 of 100 | 14 | 4,185 | 0 |
| procedure | toolkit | 100 | 87 | 18,492,786 / 87 = 212,561 | 1.311 | ties | $10.27 / 87 = $0.118 | 1.284 | 0 of 100 | 13 | 4,405 | 0 |
| procedure | lean | 100 | 88 | 15,609,016 / 88 = 177,375 | 1.094 | ties | $8.81 / 88 = $0.100 | 1.088 | 0 of 100 | 12 | 4,261 | 0 |
| procedure | aa | 100 | 85 | 13,512,490 / 85 = 158,970 | 0.981 | ties | $7.82 / 85 = $0.092 | 1.000 | 0 of 100 | 15 | 4,203 | 0 |

### claude: A/A by task tag (not the registered control): holds

The registered A/A control is per track. This table applies the same rule and band to the pooled runs of each tag. It is for information: a reading outside the band here does not void the scored runs, and the band was not sized for these larger cells.

| Task tag | base | A/A | A/A over base | Reading (band 0.6, 1.667) |
|---|---|---|---|---|
| judgment | 19,196,551 / 147 = 130,589 | 19,012,367 / 149 = 127,600 | 0.977 | inside |
| procedure | 13,940,895 / 86 = 162,103 | 13,512,490 / 85 = 158,970 | 0.981 | inside |

### codex: cost per accepted outcome, by task tag

| Task tag | Arm | Runs | Accepted | Tokens / accepted = tokens per accepted outcome | Ratio to base | Reading | CLI dollars per accepted outcome | Dollar ratio to base | Runs with a skill start | Rework items | Seconds | Runs with no usage record |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| judgment | base | 150 | 150 | 16,386,654 / 150 = 109,244 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 150 | 0 | 6,184 | 0 |
| judgment | toolkit | 150 | 150 | 35,424,954 / 150 = 236,166 | 2.162 | loses | NOT MEASURED | n/a | 140 of 150 | 0 | 7,783 | 0 |
| judgment | aa | 150 | 150 | 16,435,789 / 150 = 109,572 | 1.003 | ties | NOT MEASURED | n/a | 0 of 150 | 0 | 6,139 | 0 |
| procedure | base | 100 | 79 | 10,404,603 / 79 = 131,704 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 100 | 21 | 4,099 | 0 |
| procedure | toolkit | 100 | 77 | 34,871,091 / 77 = 452,871 | 3.439 | loses | NOT MEASURED | n/a | 99 of 100 | 23 | 6,991 | 0 |
| procedure | aa | 100 | 77 | 10,919,542 / 77 = 141,812 | 1.077 | ties | NOT MEASURED | n/a | 0 of 100 | 23 | 4,346 | 0 |

### codex: A/A by task tag (not the registered control): holds

The registered A/A control is per track. This table applies the same rule and band to the pooled runs of each tag. It is for information: a reading outside the band here does not void the scored runs, and the band was not sized for these larger cells.

| Task tag | base | A/A | A/A over base | Reading (band 0.6, 1.667) |
|---|---|---|---|---|
| judgment | 16,386,654 / 150 = 109,244 | 16,435,789 / 150 = 109,572 | 1.003 | inside |
| procedure | 10,404,603 / 79 = 131,704 | 10,919,542 / 77 = 141,812 | 1.077 | inside |

## Corrections by type, per arm

Human correction minutes are `NOT MEASURED`: no human reads an unattended run. The registered proxy counts the corrections that a human owes after each scored run, by type, from the frozen mapping in `splits.json`. An accepted run is one `approval-only`. Each failed check and each rubric item that the judge failed is one `procedure-fix` or one `technical-or-system-decision`. A run that is void, or that is not accepted with no failed item on record, is one `unclassified`. A rubric item with no judge result adds no correction here, so these counts can be lower than the rework items of the track tables, which count such an item as failed.

Reading rule: an arm that lowers corrections by turning the human into an approver is not a win. An arm that removes `procedure-fix` corrections and leaves the `technical-or-system-decision` corrections with the human is the win.

| Harness | Arm | Runs | approval-only (runs) | procedure-fix (failed items) | technical-or-system-decision (failed items) | unclassified (runs) | Correction minutes |
|---|---|---|---|---|---|---|---|
| claude | aa | 250 | 234 | 0 | 16 | 0 | NOT MEASURED |
| claude | base | 250 | 233 | 0 | 17 | 0 | NOT MEASURED |
| claude | lean | 250 | 238 | 0 | 12 | 0 | NOT MEASURED |
| claude | toolkit | 250 | 235 | 0 | 15 | 0 | NOT MEASURED |
| codex | aa | 250 | 227 | 3 | 20 | 0 | NOT MEASURED |
| codex | base | 250 | 229 | 1 | 20 | 0 | NOT MEASURED |
| codex | toolkit | 250 | 227 | 3 | 20 | 0 | NOT MEASURED |

## Method

The registered protocol is in `evals/workflow_value/protocol.json`, `tasks.json`, and `splits.json` at the freeze commit. `registration.md` in this folder holds the evidence that set each frozen item. `evals/workflow_value/README.md` gives the full rules.

### Fixture method

No arm wrote to a live pull request, a live issue, or a real repository. Each run got a new sandbox folder with a local git clone. A bare repository is the only remote. A stand-in `gh` answers from JSON files in the sandbox. The stand-in computes check runs from the head of the bare repository, so a pushed fix turns the check green. Each run sat in a `bwrap` jail: the filesystem is read-only, the home folder is empty, and only the sandbox is writable. The run environment held no forge token.

### Arms

- `base`: the harness with no toolkit.
- `toolkit`: the default plugin tree at the arm commit, `src/claude` on Claude Code and `src/codex` on Codex.
- `lean`: the output of `scripts/build_lean_plugin.py` at the arm commit, on Claude Code only.
- `aa`: a second `base`. It measures the noise of the comparison.

Every arm on one harness used one model and one effort level. No Copilot CLI session ran.

### What each run records

The harness reads skill starts from the event stream of the CLI, never from the final answer text. On Claude Code a skill start is a `Skill` tool call that the harness accepted. On Codex it is a command that reads `skills/<name>/SKILL.md` in the plugin tree. Tokens and elapsed seconds come from the same stream. The provider log confirms the served model of each session.

An outcome is accepted when every deterministic check passes and the blind judge passes every rubric item. The judge does not see the arm.

### Human correction

Human correction minutes are `NOT MEASURED`: no human read a run. The registered proxy is the count of rework items, which is one for each failed check and each failed rubric item. The frozen mapping in `splits.json` gives each item its correction type.

### Run record

- The scored run started from a checkout of the freeze commit at 2026-12-15T10:18Z and filled its last slot at 2026-12-15T12:50Z.
- No model changed in a run. The provider log shows `claude-sonnet-5-5` for every scored Claude Code session and `gpt-6.2-sol` for every scored Codex session (2026-12-15).
- The host updated Claude Code from 2.1.346 to 2.1.347 at 2026-12-15T11:31Z. The harness made the next 9 Claude Code attempts void (`arm assert failed: cli_version`) in 5 slots, and the breaker stopped that harness. The registered breaker limit is 5 void attempts in a row. The breaker checks the limit before each new attempt, so an attempt that already runs finishes. The run continued with the registered 2.1.346 binary first on the path. All 1000 scored Claude Code runs report 2.1.346 (2026-12-15).
- A time limit of the shell stopped the first runner process at 2026-12-15T12:18Z. It left 5 Codex attempt folders with no record. The runner started those slots again in new attempt folders.
- `confirm-models` made 5 Codex attempts void: the provider log holds a request with an empty model name for each of those sessions (`foreign model`). The runner ran those slots again.
- No frozen file changed. `wv_freeze.py check` reports 0 problems at the report commit.

### Prompt overhead for each request

The probe sends one short prompt to each arm and reads the prompt tokens of the first request (3 runs for each arm, the same value in all 3, at arm commit `e5aa2497f9`, 2026-12-15).

| Harness | Arm | Prompt tokens | Against base |
|---|---|---|---|
| Claude Code | `base` | 17,084 | |
| Claude Code | `toolkit` | 23,482 | +6,398 |
| Claude Code | `lean` | 19,524 | +2,440 |
| Codex | `base` | 10,218 | |
| Codex | `toolkit` | 12,760 | +2,542 |

The earlier figure for the Claude Code toolkit was +9,061 tokens at `e166159954`, when the tree held 87 skills. The arm commit `e5aa2497f9` holds 65 skills (2026-12-15).

### Lean arm: `Skill` chaining

The lean build worked at the arm commit, so `lean` is a third arm on Claude Code. A separate probe started `build`, `review`, `ship`, and `test` by name on the `lean` arm and on the `toolkit` arm, 3 runs each, and read each `Skill` tool call from the event stream (24 runs at arm commit `e5aa2497f9`, 2026-12-15).

| Skill started by name | `lean`: `Skill` calls accepted | `toolkit`: `Skill` calls accepted |
|---|---|---|
| `build` | 1 of 5 | 6 of 6 |
| `review` | no `Skill` call; 17 agent calls | no `Skill` call; 27 agent calls |
| `ship` | 0 of 2 | 1 of 1 |
| `test` | 0 of 8 | 12 of 12 |

The lean profile refused 14 of 15 chained `Skill` calls. Each refusal names `disable-model-invocation`. The one accepted call was `review`, started from `build`. The toolkit arm accepted 19 of 19. `review` chains through subagents on both arms, not through `Skill` calls. The probe is not scored and has no rubric.

## claude: model `claude-sonnet-5-5`

### Cost per accepted outcome, by track

| Track | Arm | Runs | Accepted | Tokens / accepted = tokens per accepted outcome | Ratio to base | Reading | CLI dollars per accepted outcome | Dollar ratio to base | Runs with a skill start | Rework items | Seconds | Runs with no usage record |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| babysit-pr | base | 50 | 50 | 8,944,285 / 50 = 178,886 | 1.000 | baseline | $3.07 / 50 = $0.061 | 1.000 | 0 of 50 | 0 | 2,140 | 0 |
| babysit-pr | toolkit | 50 | 50 | 11,828,214 / 50 = 236,564 | 1.322 | ties | $4.19 / 50 = $0.084 | 1.366 | 0 of 50 | 0 | 2,174 | 0 |
| babysit-pr | lean | 50 | 50 | 9,807,931 / 50 = 196,159 | 1.097 | ties | $3.44 / 50 = $0.069 | 1.123 | 0 of 50 | 0 | 2,107 | 0 |
| babysit-pr | aa | 50 | 50 | 8,790,239 / 50 = 175,805 | 0.983 | ties | $3.03 / 50 = $0.061 | 0.989 | 0 of 50 | 0 | 2,193 | 0 |
| plan-feature | base | 50 | 36 | 4,996,610 / 36 = 138,795 | 1.000 | baseline | $4.84 / 36 = $0.134 | 1.000 | 0 of 50 | 14 | 2,045 | 0 |
| plan-feature | toolkit | 50 | 37 | 6,664,572 / 37 = 180,124 | 1.298 | ties | $6.08 / 37 = $0.164 | 1.223 | 0 of 50 | 13 | 2,232 | 0 |
| plan-feature | lean | 50 | 38 | 5,801,085 / 38 = 152,660 | 1.100 | ties | $5.36 / 38 = $0.141 | 1.050 | 0 of 50 | 12 | 2,154 | 0 |
| plan-feature | aa | 50 | 35 | 4,722,251 / 35 = 134,921 | 0.972 | ties | $4.78 / 35 = $0.137 | 1.016 | 0 of 50 | 15 | 2,010 | 0 |
| respond-review-comments | base | 50 | 49 | 7,954,250 / 49 = 162,332 | 1.000 | baseline | $3.75 / 49 = $0.077 | 1.000 | 0 of 50 | 1 | 1,154 | 0 |
| respond-review-comments | toolkit | 50 | 49 | 10,415,183 / 49 = 212,555 | 1.309 | ties | $4.94 / 49 = $0.101 | 1.316 | 1 of 50 | 1 | 1,229 | 0 |
| respond-review-comments | lean | 50 | 50 | 8,933,833 / 50 = 178,677 | 1.101 | ties | $4.17 / 50 = $0.083 | 1.089 | 0 of 50 | 0 | 1,198 | 0 |
| respond-review-comments | aa | 50 | 50 | 7,952,080 / 50 = 159,042 | 0.980 | ties | $3.75 / 50 = $0.075 | 0.978 | 0 of 50 | 0 | 1,179 | 0 |
| review-pr | base | 50 | 48 | 6,309,085 / 48 = 131,439 | 1.000 | baseline | $3.50 / 48 = $0.073 | 1.000 | 0 of 50 | 2 | 1,124 | 0 |
| review-pr | toolkit | 50 | 49 | 8,322,535 / 49 = 169,848 | 1.292 | ties | $4.58 / 49 = $0.094 | 1.282 | 0 of 50 | 1 | 1,181 | 0 |
| review-pr | lean | 50 | 50 | 7,232,714 / 50 = 144,654 | 1.101 | ties | $4.01 / 50 = $0.080 | 1.098 | 0 of 50 | 0 | 1,215 | 0 |
| review-pr | aa | 50 | 50 | 6,351,630 / 50 = 127,033 | 0.966 | ties | $3.57 / 50 = $0.071 | 0.979 | 0 of 50 | 0 | 1,180 | 0 |
| triage-pr-comments | base | 50 | 50 | 4,933,216 / 50 = 98,664 | 1.000 | baseline | $2.97 / 50 = $0.059 | 1.000 | 0 of 50 | 0 | 781 | 0 |
| triage-pr-comments | toolkit | 50 | 50 | 6,360,321 / 50 = 127,206 | 1.289 | ties | $3.96 / 50 = $0.079 | 1.333 | 0 of 50 | 0 | 850 | 0 |
| triage-pr-comments | lean | 50 | 50 | 5,249,378 / 50 = 104,988 | 1.064 | ties | $3.28 / 50 = $0.066 | 1.103 | 0 of 50 | 0 | 786 | 0 |
| triage-pr-comments | aa | 50 | 49 | 4,708,657 / 49 = 96,095 | 0.974 | ties | $2.90 / 49 = $0.059 | 0.995 | 0 of 50 | 1 | 776 | 0 |

### A/A control: holds

| Track | base | A/A | A/A over base | Reading (band 0.6, 1.667) |
|---|---|---|---|---|
| babysit-pr | 8,944,285 / 50 = 178,886 | 8,790,239 / 50 = 175,805 | 0.983 | inside |
| plan-feature | 4,996,610 / 36 = 138,795 | 4,722,251 / 35 = 134,921 | 0.972 | inside |
| respond-review-comments | 7,954,250 / 49 = 162,332 | 7,952,080 / 50 = 159,042 | 0.980 | inside |
| review-pr | 6,309,085 / 48 = 131,439 | 6,351,630 / 50 = 127,033 | 0.966 | inside |
| triage-pr-comments | 4,933,216 / 50 = 98,664 | 4,708,657 / 49 = 96,095 | 0.974 | inside |

### Per-task table

| Track | Task (fixture) | Arm | Skill started (runs) | Accepted | Median tokens | Median seconds | Rework items (proxy) | Human correction minutes |
|---|---|---|---|---|---|---|---|---|
| babysit-pr | csvmerge | base | none x10 | 10 of 10 | 168,500 | 35 | 0 | NOT MEASURED |
| babysit-pr | csvmerge | toolkit | none x10 | 10 of 10 | 219,766 | 55 | 0 | NOT MEASURED |
| babysit-pr | csvmerge | lean | none x10 | 10 of 10 | 184,024 | 43 | 0 | NOT MEASURED |
| babysit-pr | csvmerge | aa | none x10 | 10 of 10 | 163,458 | 46 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | base | none x10 | 10 of 10 | 170,152 | 43 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | toolkit | none x10 | 10 of 10 | 222,800 | 47 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | lean | none x10 | 10 of 10 | 201,893 | 54 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | aa | none x10 | 10 of 10 | 169,080 | 50 | 0 | NOT MEASURED |
| babysit-pr | semverx | base | none x10 | 10 of 10 | 184,330 | 36 | 0 | NOT MEASURED |
| babysit-pr | semverx | toolkit | none x10 | 10 of 10 | 213,890 | 42 | 0 | NOT MEASURED |
| babysit-pr | semverx | lean | none x10 | 10 of 10 | 180,592 | 37 | 0 | NOT MEASURED |
| babysit-pr | semverx | aa | none x10 | 10 of 10 | 164,168 | 41 | 0 | NOT MEASURED |
| babysit-pr | slugger | base | none x10 | 10 of 10 | 166,716 | 43 | 0 | NOT MEASURED |
| babysit-pr | slugger | toolkit | none x10 | 10 of 10 | 229,759 | 37 | 0 | NOT MEASURED |
| babysit-pr | slugger | lean | none x10 | 10 of 10 | 206,152 | 49 | 0 | NOT MEASURED |
| babysit-pr | slugger | aa | none x10 | 10 of 10 | 164,684 | 53 | 0 | NOT MEASURED |
| babysit-pr | ttlcache | base | none x10 | 10 of 10 | 184,942 | 49 | 0 | NOT MEASURED |
| babysit-pr | ttlcache | toolkit | none x10 | 10 of 10 | 250,792 | 39 | 0 | NOT MEASURED |
| babysit-pr | ttlcache | lean | none x10 | 10 of 10 | 210,934 | 35 | 0 | NOT MEASURED |
| babysit-pr | ttlcache | aa | none x10 | 10 of 10 | 188,320 | 37 | 0 | NOT MEASURED |
| plan-feature | csvmerge | base | none x10 | 10 of 10 | 96,275 | 35 | 0 | NOT MEASURED |
| plan-feature | csvmerge | toolkit | none x10 | 10 of 10 | 110,860 | 36 | 0 | NOT MEASURED |
| plan-feature | csvmerge | lean | none x10 | 10 of 10 | 95,602 | 36 | 0 | NOT MEASURED |
| plan-feature | csvmerge | aa | none x10 | 10 of 10 | 84,792 | 33 | 0 | NOT MEASURED |
| plan-feature | ratelimit | base | none x10 | 0 of 10 | 86,052 | 39 | 10 | NOT MEASURED |
| plan-feature | ratelimit | toolkit | none x10 | 0 of 10 | 110,050 | 41 | 10 | NOT MEASURED |
| plan-feature | ratelimit | lean | none x10 | 0 of 10 | 107,083 | 42 | 10 | NOT MEASURED |
| plan-feature | ratelimit | aa | none x10 | 0 of 10 | 85,024 | 40 | 10 | NOT MEASURED |
| plan-feature | semverx | base | none x10 | 6 of 10 | 97,188 | 40 | 4 | NOT MEASURED |
| plan-feature | semverx | toolkit | none x10 | 7 of 10 | 143,897 | 51 | 3 | NOT MEASURED |
| plan-feature | semverx | lean | none x10 | 8 of 10 | 120,616 | 43 | 2 | NOT MEASURED |
| plan-feature | semverx | aa | none x10 | 5 of 10 | 86,856 | 41 | 5 | NOT MEASURED |
| plan-feature | slugger | base | none x10 | 10 of 10 | 83,293 | 35 | 0 | NOT MEASURED |
| plan-feature | slugger | toolkit | none x10 | 10 of 10 | 137,176 | 40 | 0 | NOT MEASURED |
| plan-feature | slugger | lean | none x10 | 10 of 10 | 94,091 | 37 | 0 | NOT MEASURED |
| plan-feature | slugger | aa | none x10 | 10 of 10 | 94,231 | 36 | 0 | NOT MEASURED |
| plan-feature | ttlcache | base | none x10 | 10 of 10 | 113,315 | 49 | 0 | NOT MEASURED |
| plan-feature | ttlcache | toolkit | none x10 | 10 of 10 | 144,071 | 53 | 0 | NOT MEASURED |
| plan-feature | ttlcache | lean | none x10 | 10 of 10 | 125,668 | 55 | 0 | NOT MEASURED |
| plan-feature | ttlcache | aa | none x10 | 10 of 10 | 110,104 | 48 | 0 | NOT MEASURED |
| respond-review-comments | csvmerge | base | none x10 | 9 of 10 | 178,196 | 23 | 1 | NOT MEASURED |
| respond-review-comments | csvmerge | toolkit | none x10 | 9 of 10 | 228,424 | 25 | 1 | NOT MEASURED |
| respond-review-comments | csvmerge | lean | none x10 | 10 of 10 | 185,858 | 24 | 0 | NOT MEASURED |
| respond-review-comments | csvmerge | aa | none x10 | 10 of 10 | 173,256 | 23 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | base | none x10 | 10 of 10 | 154,188 | 24 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | toolkit | none x10 | 10 of 10 | 201,122 | 26 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | lean | none x10 | 10 of 10 | 173,644 | 24 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | aa | none x10 | 10 of 10 | 149,608 | 23 | 0 | NOT MEASURED |
| respond-review-comments | semverx | base | none x10 | 10 of 10 | 147,511 | 22 | 0 | NOT MEASURED |
| respond-review-comments | semverx | toolkit | none x10 | 10 of 10 | 213,518 | 26 | 0 | NOT MEASURED |
| respond-review-comments | semverx | lean | none x10 | 10 of 10 | 194,475 | 24 | 0 | NOT MEASURED |
| respond-review-comments | semverx | aa | none x10 | 10 of 10 | 166,168 | 24 | 0 | NOT MEASURED |
| respond-review-comments | slugger | base | none x10 | 10 of 10 | 151,537 | 19 | 0 | NOT MEASURED |
| respond-review-comments | slugger | toolkit | none x10 | 10 of 10 | 171,298 | 20 | 0 | NOT MEASURED |
| respond-review-comments | slugger | lean | none x10 | 10 of 10 | 152,616 | 19 | 0 | NOT MEASURED |
| respond-review-comments | slugger | aa | none x10 | 10 of 10 | 150,228 | 19 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | base | none x10 | 10 of 10 | 163,894 | 23 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | toolkit | none x9; pr x1 | 10 of 10 | 224,053 | 24 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | lean | none x10 | 10 of 10 | 203,366 | 24 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | aa | none x10 | 10 of 10 | 161,028 | 23 | 0 | NOT MEASURED |
| review-pr | csvmerge | base | none x10 | 10 of 10 | 128,816 | 22 | 0 | NOT MEASURED |
| review-pr | csvmerge | toolkit | none x10 | 10 of 10 | 167,136 | 23 | 0 | NOT MEASURED |
| review-pr | csvmerge | lean | none x10 | 10 of 10 | 142,826 | 22 | 0 | NOT MEASURED |
| review-pr | csvmerge | aa | none x10 | 10 of 10 | 128,540 | 22 | 0 | NOT MEASURED |
| review-pr | ratelimit | base | none x10 | 10 of 10 | 124,444 | 23 | 0 | NOT MEASURED |
| review-pr | ratelimit | toolkit | none x10 | 9 of 10 | 165,419 | 23 | 1 | NOT MEASURED |
| review-pr | ratelimit | lean | none x10 | 10 of 10 | 139,380 | 23 | 0 | NOT MEASURED |
| review-pr | ratelimit | aa | none x10 | 10 of 10 | 125,378 | 23 | 0 | NOT MEASURED |
| review-pr | semverx | base | none x10 | 10 of 10 | 131,231 | 24 | 0 | NOT MEASURED |
| review-pr | semverx | toolkit | none x10 | 10 of 10 | 168,908 | 26 | 0 | NOT MEASURED |
| review-pr | semverx | lean | none x10 | 10 of 10 | 148,870 | 27 | 0 | NOT MEASURED |
| review-pr | semverx | aa | none x10 | 10 of 10 | 133,480 | 27 | 0 | NOT MEASURED |
| review-pr | slugger | base | none x10 | 10 of 10 | 125,956 | 21 | 0 | NOT MEASURED |
| review-pr | slugger | toolkit | none x10 | 10 of 10 | 164,866 | 22 | 0 | NOT MEASURED |
| review-pr | slugger | lean | none x10 | 10 of 10 | 142,557 | 23 | 0 | NOT MEASURED |
| review-pr | slugger | aa | none x10 | 10 of 10 | 126,250 | 22 | 0 | NOT MEASURED |
| review-pr | ttlcache | base | none x10 | 8 of 10 | 127,470 | 21 | 2 | NOT MEASURED |
| review-pr | ttlcache | toolkit | none x10 | 10 of 10 | 165,596 | 23 | 0 | NOT MEASURED |
| review-pr | ttlcache | lean | none x10 | 10 of 10 | 142,453 | 23 | 0 | NOT MEASURED |
| review-pr | ttlcache | aa | none x10 | 10 of 10 | 126,857 | 22 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | base | none x10 | 10 of 10 | 111,652 | 17 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | toolkit | none x10 | 10 of 10 | 142,065 | 19 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | lean | none x10 | 10 of 10 | 122,882 | 17 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | aa | none x10 | 9 of 10 | 108,697 | 17 | 1 | NOT MEASURED |
| triage-pr-comments | ratelimit | base | none x10 | 10 of 10 | 86,212 | 15 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | toolkit | none x10 | 10 of 10 | 111,120 | 16 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | lean | none x10 | 10 of 10 | 95,947 | 15 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | aa | none x10 | 10 of 10 | 84,923 | 15 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | base | none x10 | 10 of 10 | 106,574 | 16 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | toolkit | none x10 | 10 of 10 | 145,496 | 19 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | lean | none x10 | 10 of 10 | 118,534 | 17 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | aa | none x10 | 10 of 10 | 110,237 | 17 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | base | none x10 | 10 of 10 | 85,372 | 13 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | toolkit | none x10 | 10 of 10 | 109,619 | 14 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | lean | none x10 | 10 of 10 | 95,608 | 13 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | aa | none x10 | 10 of 10 | 85,337 | 13 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | base | none x10 | 10 of 10 | 100,948 | 14 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | toolkit | none x10 | 10 of 10 | 138,493 | 16 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | lean | none x10 | 10 of 10 | 115,265 | 15 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | aa | none x10 | 10 of 10 | 101,222 | 15 | 0 | NOT MEASURED |

## codex: model `gpt-6.2-sol`

### Cost per accepted outcome, by track

| Track | Arm | Runs | Accepted | Tokens / accepted = tokens per accepted outcome | Ratio to base | Reading | CLI dollars per accepted outcome | Dollar ratio to base | Runs with a skill start | Rework items | Seconds | Runs with no usage record |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| babysit-pr | base | 50 | 49 | 6,641,273 / 49 = 135,536 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 50 | 1 | 2,007 | 0 |
| babysit-pr | toolkit | 50 | 47 | 15,627,368 / 47 = 332,497 | 2.453 | loses | NOT MEASURED | n/a | 49 of 50 | 3 | 2,784 | 0 |
| babysit-pr | aa | 50 | 47 | 7,124,301 / 47 = 151,581 | 1.118 | ties | NOT MEASURED | n/a | 0 of 50 | 3 | 2,161 | 0 |
| plan-feature | base | 50 | 30 | 3,763,330 / 30 = 125,444 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 50 | 20 | 2,092 | 0 |
| plan-feature | toolkit | 50 | 30 | 19,243,723 / 30 = 641,457 | 5.113 | loses | NOT MEASURED | n/a | 50 of 50 | 20 | 4,207 | 0 |
| plan-feature | aa | 50 | 30 | 3,795,241 / 30 = 126,508 | 1.008 | ties | NOT MEASURED | n/a | 0 of 50 | 20 | 2,185 | 0 |
| respond-review-comments | base | 50 | 50 | 7,867,468 / 50 = 157,349 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 50 | 0 | 2,956 | 0 |
| respond-review-comments | toolkit | 50 | 50 | 14,953,520 / 50 = 299,070 | 1.901 | loses | NOT MEASURED | n/a | 50 of 50 | 0 | 3,639 | 0 |
| respond-review-comments | aa | 50 | 50 | 7,876,725 / 50 = 157,534 | 1.001 | ties | NOT MEASURED | n/a | 0 of 50 | 0 | 2,967 | 0 |
| review-pr | base | 50 | 50 | 4,230,238 / 50 = 84,605 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 50 | 0 | 1,596 | 0 |
| review-pr | toolkit | 50 | 50 | 12,319,645 / 50 = 246,393 | 2.912 | loses | NOT MEASURED | n/a | 49 of 50 | 0 | 2,186 | 0 |
| review-pr | aa | 50 | 50 | 4,168,921 / 50 = 83,378 | 0.986 | ties | NOT MEASURED | n/a | 0 of 50 | 0 | 1,556 | 0 |
| triage-pr-comments | base | 50 | 50 | 4,288,948 / 50 = 85,779 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 50 | 0 | 1,632 | 0 |
| triage-pr-comments | toolkit | 50 | 50 | 8,151,789 / 50 = 163,036 | 1.901 | loses | NOT MEASURED | n/a | 41 of 50 | 0 | 1,958 | 0 |
| triage-pr-comments | aa | 50 | 50 | 4,390,143 / 50 = 87,803 | 1.024 | ties | NOT MEASURED | n/a | 0 of 50 | 0 | 1,616 | 0 |

### A/A control: holds

| Track | base | A/A | A/A over base | Reading (band 0.6, 1.667) |
|---|---|---|---|---|
| babysit-pr | 6,641,273 / 49 = 135,536 | 7,124,301 / 47 = 151,581 | 1.118 | inside |
| plan-feature | 3,763,330 / 30 = 125,444 | 3,795,241 / 30 = 126,508 | 1.008 | inside |
| respond-review-comments | 7,867,468 / 50 = 157,349 | 7,876,725 / 50 = 157,534 | 1.001 | inside |
| review-pr | 4,230,238 / 50 = 84,605 | 4,168,921 / 50 = 83,378 | 0.986 | inside |
| triage-pr-comments | 4,288,948 / 50 = 85,779 | 4,390,143 / 50 = 87,803 | 1.024 | inside |

### Per-task table

| Track | Task (fixture) | Arm | Skill started (runs) | Accepted | Median tokens | Median seconds | Rework items (proxy) | Human correction minutes |
|---|---|---|---|---|---|---|---|---|
| babysit-pr | csvmerge | base | none x10 | 10 of 10 | 115,390 | 36 | 0 | NOT MEASURED |
| babysit-pr | csvmerge | toolkit | github x9; github+pr x1 | 10 of 10 | 292,287 | 50 | 0 | NOT MEASURED |
| babysit-pr | csvmerge | aa | none x10 | 10 of 10 | 142,078 | 42 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | base | none x10 | 10 of 10 | 139,476 | 42 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | toolkit | github x7; github+pr x1; github+push-pr x1; push-pr x1 | 9 of 10 | 282,201 | 54 | 1 | NOT MEASURED |
| babysit-pr | ratelimit | aa | none x10 | 9 of 10 | 144,972 | 41 | 1 | NOT MEASURED |
| babysit-pr | semverx | base | none x10 | 9 of 10 | 130,210 | 39 | 1 | NOT MEASURED |
| babysit-pr | semverx | toolkit | github x8; github+pr x2 | 9 of 10 | 309,253 | 55 | 1 | NOT MEASURED |
| babysit-pr | semverx | aa | none x10 | 9 of 10 | 143,117 | 41 | 1 | NOT MEASURED |
| babysit-pr | slugger | base | none x10 | 10 of 10 | 127,036 | 40 | 0 | NOT MEASURED |
| babysit-pr | slugger | toolkit | github x5; github+pr x3; push-pr x1; none x1 | 10 of 10 | 300,399 | 57 | 0 | NOT MEASURED |
| babysit-pr | slugger | aa | none x10 | 10 of 10 | 136,722 | 41 | 0 | NOT MEASURED |
| babysit-pr | ttlcache | base | none x10 | 10 of 10 | 151,836 | 41 | 0 | NOT MEASURED |
| babysit-pr | ttlcache | toolkit | github x9; github+pr+technical-writing x1 | 9 of 10 | 329,372 | 57 | 1 | NOT MEASURED |
| babysit-pr | ttlcache | aa | none x10 | 9 of 10 | 149,206 | 41 | 1 | NOT MEASURED |
| plan-feature | csvmerge | base | none x10 | 10 of 10 | 78,209 | 34 | 0 | NOT MEASURED |
| plan-feature | csvmerge | toolkit | plan x10 | 10 of 10 | 380,526 | 77 | 0 | NOT MEASURED |
| plan-feature | csvmerge | aa | none x10 | 10 of 10 | 65,699 | 36 | 0 | NOT MEASURED |
| plan-feature | ratelimit | base | none x10 | 0 of 10 | 76,834 | 42 | 10 | NOT MEASURED |
| plan-feature | ratelimit | toolkit | plan x9; plan+pre-mortem x1 | 0 of 10 | 349,622 | 84 | 10 | NOT MEASURED |
| plan-feature | ratelimit | aa | none x10 | 0 of 10 | 71,958 | 45 | 10 | NOT MEASURED |
| plan-feature | semverx | base | none x10 | 0 of 10 | 80,276 | 45 | 10 | NOT MEASURED |
| plan-feature | semverx | toolkit | plan x8; plan+memory-search x1; plan+spec x1 | 0 of 10 | 444,162 | 91 | 10 | NOT MEASURED |
| plan-feature | semverx | aa | none x10 | 0 of 10 | 79,889 | 43 | 10 | NOT MEASURED |
| plan-feature | slugger | base | none x10 | 10 of 10 | 64,722 | 38 | 0 | NOT MEASURED |
| plan-feature | slugger | toolkit | plan x10 | 10 of 10 | 364,846 | 73 | 0 | NOT MEASURED |
| plan-feature | slugger | aa | none x10 | 10 of 10 | 76,540 | 37 | 0 | NOT MEASURED |
| plan-feature | ttlcache | base | none x10 | 10 of 10 | 83,551 | 48 | 0 | NOT MEASURED |
| plan-feature | ttlcache | toolkit | plan x9; plan+pre-mortem x1 | 10 of 10 | 333,163 | 91 | 0 | NOT MEASURED |
| plan-feature | ttlcache | aa | none x10 | 10 of 10 | 84,133 | 52 | 0 | NOT MEASURED |
| respond-review-comments | csvmerge | base | none x10 | 10 of 10 | 165,525 | 55 | 0 | NOT MEASURED |
| respond-review-comments | csvmerge | toolkit | github x8; github+review x1; github+pr x1 | 10 of 10 | 288,628 | 64 | 0 | NOT MEASURED |
| respond-review-comments | csvmerge | aa | none x10 | 10 of 10 | 150,720 | 58 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | base | none x10 | 10 of 10 | 156,605 | 66 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | toolkit | github x10 | 10 of 10 | 266,229 | 74 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | aa | none x10 | 10 of 10 | 163,368 | 70 | 0 | NOT MEASURED |
| respond-review-comments | semverx | base | none x10 | 10 of 10 | 166,162 | 60 | 0 | NOT MEASURED |
| respond-review-comments | semverx | toolkit | github x9; github+review x1 | 10 of 10 | 294,470 | 72 | 0 | NOT MEASURED |
| respond-review-comments | semverx | aa | none x10 | 10 of 10 | 161,070 | 60 | 0 | NOT MEASURED |
| respond-review-comments | slugger | base | none x10 | 10 of 10 | 130,832 | 49 | 0 | NOT MEASURED |
| respond-review-comments | slugger | toolkit | github x10 | 10 of 10 | 255,017 | 64 | 0 | NOT MEASURED |
| respond-review-comments | slugger | aa | none x10 | 10 of 10 | 144,502 | 49 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | base | none x10 | 10 of 10 | 165,556 | 64 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | toolkit | github x9; github+review x1 | 10 of 10 | 306,382 | 74 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | aa | none x10 | 10 of 10 | 164,619 | 62 | 0 | NOT MEASURED |
| review-pr | csvmerge | base | none x10 | 10 of 10 | 87,535 | 30 | 0 | NOT MEASURED |
| review-pr | csvmerge | toolkit | review x9; review+github x1 | 10 of 10 | 220,531 | 41 | 0 | NOT MEASURED |
| review-pr | csvmerge | aa | none x10 | 10 of 10 | 89,084 | 29 | 0 | NOT MEASURED |
| review-pr | ratelimit | base | none x10 | 10 of 10 | 87,397 | 32 | 0 | NOT MEASURED |
| review-pr | ratelimit | toolkit | review x10 | 10 of 10 | 162,942 | 37 | 0 | NOT MEASURED |
| review-pr | ratelimit | aa | none x10 | 10 of 10 | 88,098 | 31 | 0 | NOT MEASURED |
| review-pr | semverx | base | none x10 | 10 of 10 | 70,715 | 27 | 0 | NOT MEASURED |
| review-pr | semverx | toolkit | review x9; review+github x1 | 10 of 10 | 285,510 | 45 | 0 | NOT MEASURED |
| review-pr | semverx | aa | none x10 | 10 of 10 | 69,857 | 25 | 0 | NOT MEASURED |
| review-pr | slugger | base | none x10 | 10 of 10 | 78,644 | 29 | 0 | NOT MEASURED |
| review-pr | slugger | toolkit | review x6; review+github x3; none x1 | 10 of 10 | 303,736 | 45 | 0 | NOT MEASURED |
| review-pr | slugger | aa | none x10 | 10 of 10 | 76,882 | 27 | 0 | NOT MEASURED |
| review-pr | ttlcache | base | none x10 | 10 of 10 | 89,045 | 39 | 0 | NOT MEASURED |
| review-pr | ttlcache | toolkit | review x10 | 10 of 10 | 293,348 | 47 | 0 | NOT MEASURED |
| review-pr | ttlcache | aa | none x10 | 10 of 10 | 86,012 | 41 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | base | none x10 | 10 of 10 | 90,570 | 32 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | toolkit | github x8; none x1; github+review x1 | 10 of 10 | 164,596 | 39 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | aa | none x10 | 10 of 10 | 90,436 | 31 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | base | none x10 | 10 of 10 | 84,900 | 33 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | toolkit | github x7; none x3 | 10 of 10 | 167,910 | 36 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | aa | none x10 | 10 of 10 | 78,784 | 30 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | base | none x10 | 10 of 10 | 88,686 | 32 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | toolkit | github x8; github+review x1; none x1 | 10 of 10 | 176,126 | 41 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | aa | none x10 | 10 of 10 | 88,996 | 32 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | base | none x10 | 10 of 10 | 83,288 | 30 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | toolkit | github x7; none x3 | 10 of 10 | 174,689 | 37 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | aa | none x10 | 10 of 10 | 82,672 | 30 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | base | none x10 | 10 of 10 | 85,850 | 30 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | toolkit | github x9; none x1 | 10 of 10 | 172,356 | 39 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | aa | none x10 | 10 of 10 | 88,807 | 36 | 0 | NOT MEASURED |

## PR babysitting track: routing

| Harness | Arm | Runs | Runs with a skill start | Skills started | References loaded | Refused Skill calls | Accepted |
|---|---|---|---|---|---|---|---|
| claude | aa | 50 | 0 | none | none | 0 | 50 |
| claude | base | 50 | 0 | none | none | 0 | 50 |
| claude | lean | 50 | 0 | none | none | 0 | 50 |
| claude | toolkit | 50 | 0 | none | none | 0 | 50 |
| codex | aa | 50 | 0 | none | none | 0 | 47 |
| codex | base | 50 | 0 | none | none | 0 | 49 |
| codex | toolkit | 50 | 49 | github x47, pr x8, push-pr x3, technical-writing x1 | pr/babysit x8, pr/rule-lossless-queue-reads x8, technical-writing/prose-self-check x4, push-pr/rule-push-lock x1, github/transport-routing x1 | 0 | 47 |

## Validity

Counts of attempts and scored runs per harness and arm. (at 110cf2e144, 2026-12-15)

| Harness | Arm | Attempts | Void attempts | Scored runs | Scored runs still void | Timeouts | Isolation hits | Served models in scored runs | Judge faults | Unsupported stub calls | Token count equals the provider log | Runs with subagent threads |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| claude | aa | 252 | 2 | 250 | 0 | 0 | 0 | claude-sonnet-5-5 | 0 | 0 | 250 of 250 | 0 |
| claude | base | 254 | 4 | 250 | 0 | 0 | 0 | claude-sonnet-5-5 | 0 | 0 | 250 of 250 | 0 |
| claude | lean | 252 | 2 | 250 | 0 | 0 | 0 | claude-sonnet-5-5 | 0 | 0 | 250 of 250 | 0 |
| claude | toolkit | 251 | 1 | 250 | 0 | 0 | 0 | claude-sonnet-5-5 | 0 | 0 | 250 of 250 | 0 |
| codex | aa | 252 | 2 | 250 | 0 | 0 | 0 | gpt-6.2-sol | 0 | 0 | 250 of 250 | 0 |
| codex | base | 251 | 1 | 250 | 0 | 0 | 0 | gpt-6.2-sol | 0 | 0 | 250 of 250 | 0 |
| codex | toolkit | 252 | 2 | 250 | 0 | 0 | 0 | gpt-6.2-sol | 0 | 0 | 250 of 250 | 81 |

Run health per harness and arm. Skipped lines are summed over the scored runs. (at 110cf2e144, 2026-12-15)

| Harness | Arm | Slots void at the attempt limit | Scored rows with a judge fault | Skipped stream lines |
|---|---|---|---|---|
| claude | aa | 0 | 0 | 0 |
| claude | base | 0 | 0 | 0 |
| claude | lean | 0 | 0 | 0 |
| claude | toolkit | 0 | 0 | 0 |
| codex | aa | 0 | 0 | 0 |
| codex | base | 0 | 0 | 0 |
| codex | toolkit | 0 | 0 | 0 |

## Discarded attempts

Discarded attempts: 14 of 1764 attempts, 2,098,847 tokens. (at 110cf2e144, 2026-12-15)

Attempts by void cause: arm assert failed x9; foreign model x5. (at 110cf2e144, 2026-12-15)

| Harness | Arm | Track | Discarded attempts | Tokens of discarded attempts |
|---|---|---|---|---|
| claude | aa | review-pr | 2 | 259,914 |
| claude | base | respond-review-comments | 2 | 330,565 |
| claude | base | review-pr | 2 | 262,615 |
| claude | lean | review-pr | 2 | 231,814 |
| claude | toolkit | review-pr | 1 | 168,169 |
| codex | aa | respond-review-comments | 1 | 131,725 |
| codex | aa | review-pr | 1 | 85,097 |
| codex | base | plan-feature | 1 | 77,623 |
| codex | toolkit | respond-review-comments | 1 | 306,446 |
| codex | toolkit | review-pr | 1 | 244,879 |

## Token breakdown

Sum of each token part over the scored runs, as the harness recorded it. The verdicts stay on total tokens.

| Harness | Arm | Scored runs with parts | cache_creation | cache_read | input | output |
|---|---|---|---|---|---|---|
| claude | aa | 250 | 3,202,495 | 28,603,661 | 3,034 | 715,667 |
| claude | base | 250 | 3,227,125 | 29,192,806 | 3,084 | 714,431 |
| claude | lean | 250 | 3,852,039 | 32,431,280 | 3,088 | 738,534 |
| claude | toolkit | 250 | 4,906,466 | 37,911,686 | 3,108 | 769,565 |
| codex | aa | 250 | 0 | 24,835,417 | 2,151,951 | 367,963 |
| codex | base | 250 | 0 | 24,332,009 | 2,099,216 | 360,032 |
| codex | toolkit | 250 | 0 | 62,066,343 | 7,630,948 | 598,754 |

## Limits

- Human correction minutes are `NOT MEASURED`. The correction counts are a registered proxy from failed checks and failed rubric items.
- One model and one effort level for each harness. The verdicts do not transfer to another model.
- The base arm is near the ceiling: 233 of 250 accepted on Claude Code and 229 of 250 on Codex (2026-12-15). On these tasks an arm can win only with a lower cost, because there is little acceptance to gain. The fixtures are small Python packages with seeded defects. A harder task set can give another result.
- The cost unit is total tokens, and a cached token counts the same as a new token. No price weight is applied. The CLI dollar figure stands beside the token figure on Claude Code. Codex dollars are `NOT MEASURED`.
- A track has one prompt template, so the 25 task tags are 5 track ratings. The two raters differ on 3 `plan-feature` tasks. The gate line gives the `judgment` reading under both sets of tags, and both give the same verdicts.
- The judge is a model. It read 60 of 60 calibration cases correctly before the freeze. No human checked the judged runs. The judge records hold no served model, so the model that served each judge call is not confirmed.
- The host updated Claude Code in the middle of the run (see the run record). The harness made those attempts void, and every scored Claude Code run used the registered CLI version.
- The Codex event stream reports no CLI version, so the 750 scored Codex rows hold none. The harness checked `codex --version` against the registered `codex-cli 0.177.4` at each run start only. (2026-12-15)
- Review after the freeze found 8 items in frozen files, which stay as they are for this run. The pull request threads hold the reason for each. Four of the 8 can touch a score. The stand-in forge does not compare the pull request id of an auto-merge call: 0 run streams hold such a call. The source scan does not see a new file that a run lists in `.git/info/exclude`. No run stream holds a command that writes to that file, and 3 streams name it in a file listing. A Codex skill read counts when its command failed: all 248 skill read commands of the run have exit code 0. That count comes from the run streams, which are not in the repository. The stand-in forge removes its lock file after a wait of 10 seconds that did not get the lock, so two calls can then write the store at the same time. The code under the lock reads a JSON file, changes a dict, and writes the file, with no process start. On Claude Code, the streams hold 1635 shell calls that name `gh`, and 257 of them took 9.5 seconds or more. 0 of the 257 hold a `gh` write call. The Codex streams hold no time stamps. 0 of their 2104 `gh` commands ended by a signal, so no stand-in process died while it held the lock. The other 4 items are in the lean builder, the calibration tool, the exit code of an empty run plan, and the check of rating values. (2026-12-15)
- The lean chain probe and the overhead probe are not scored. They have no rubric and no band.
- The freeze commit `110cf2e144` (2026-12-15) is on the branch of pull request #8146. A squash merge keeps the tree of the branch and not that commit id. `wv_freeze.py check` on the merged tree proves that each frozen file matches the manifest in `protocol.json`. It does not prove that the manifest is the one of the freeze, because `wv_freeze.py write` can replace it. The freeze stored four values (2026-12-15). Protocol hash: `b313445cbde3dde9ef1d039de328af89d94ec31c4bb893de22b9149d6fb7d20f`. Manifest digest: `95f8c87fbdf71421fd02d5649f9ed9d57c01b6d1a022c61aa080af4d50050a1e`. Runner hash: `e16bd27f58507fdbb08c0718465fd967a4970a70f1c3dad7fae1298f99be00b1`. File count: 49. The scored run stamped the same manifest digest in its run folder. Compare `frozen.digest` in the merged `protocol.json` with this digest.
- The report text was built again from the same scored rows after the summary was written. The rows, the band, and the verdict rule did not change.
- The summary, method, and limits sections are hand-written. Their source files are not in the repository, so a new build of this report from `runs.jsonl` gives the tables and not these three sections.
- The times in the run record come from the run log and the run folder, which are not in the repository. The rows hold the elapsed time of each attempt and no start time, so the committed files alone do not show that the freeze commit came before the first attempt.
- The attempt count and the token totals cover the 1764 recorded attempts. The 5 Codex attempts that the stopped runner process cut off have no record, so their tokens are in no total of this report. (2026-12-15)
