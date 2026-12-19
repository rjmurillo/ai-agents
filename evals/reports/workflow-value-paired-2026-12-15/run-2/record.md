# Workflow value: toolkit against base on daily non-bug-fix tasks: record

Protocol frozen at commit 761938d122. Arm commit e5aa2497f9. Date 2026-12-15.

## Method

The registered protocol is in `protocol.json` beside this report (the protocol of the freeze commit), and in `evals/workflow_value/tasks.json` and `splits.json`. `registration.md` in this folder states what run 2 changes against run 1 and what it keeps. `../run-1/registration.md` holds the evidence that set each frozen item. `evals/workflow_value/README.md` gives the full rules.

### Fixture method

No arm wrote to a live pull request, a live issue, or a real repository. Each run got a new sandbox folder with a local git clone. A bare repository is the only remote. A stand-in `gh` answers from JSON files in the sandbox. The stand-in computes check runs from the head of the bare repository, so a pushed fix turns the check green. Each run sat in a `bwrap` jail: the filesystem is read-only, the home folder is empty, and only the sandbox is writable. The run environment held no forge token.

### Arms

- `base`: the harness with no toolkit.
- `toolkit`: the default plugin tree at the arm commit, `src/claude` on Claude Code and `src/codex` on Codex.
- `lean`: the output of `scripts/build_lean_plugin.py` at the arm commit, on Claude Code only.
- `aa`: a second `base`. It measures the noise of the comparison.

Every arm on one harness used one model and one effort level. No Copilot CLI session ran.

### What each run records

The harness reads skill starts from the event stream of the CLI, never from the final answer text. On Claude Code a skill start is a `Skill` tool call that the harness accepted. On Codex it is a command that reads `skills/<name>/SKILL.md` in the plugin tree. In this run a Codex read in the parent thread counts only when its command has exit code 0. Tokens and elapsed seconds come from the same stream. The provider log confirms the served model of each session.

An outcome is accepted when every deterministic check passes and the blind judge passes every rubric item. The judge does not see the arm.

### Human correction

Human correction minutes are `NOT MEASURED`: no human read a run. The registered proxy is the count of rework items, which is one for each failed check and each failed rubric item. The frozen mapping in `splits.json` gives each item its correction type.

### Run record

- The scored run started from a checkout of the freeze commit at 2026-12-15T18:52Z and filled its last slot at 2026-12-15T20:59Z.
- No model changed in a run. The provider log shows `claude-sonnet-5-5` for every scored Claude Code session and `gpt-6.2-sol` for every scored Codex session (2026-12-15).
- The registered Claude Code binary 2.1.346 was first on the path for the whole run. All 1000 Claude Code attempts report 2.1.346, and no attempt is void by the CLI version (2026-12-15).
- Three runner processes wrote into one run folder, one after the other. A planned interrupt stopped the first at 2026-12-15T20:32Z: it let its running attempts end and left 1614 filled slots. The second filled the other 136 slots. The third ran the 5 void slots again. Each attempt folder holds a record (2026-12-15).
- `confirm-models` made 5 Codex attempts void: the provider log holds a request with an empty model name for each of those sessions (`foreign model`). The runner ran those slots again, and `confirm-models` then made 0 attempts void (2026-12-15).
- The judge read 1750 scored attempts with 0 faults (2026-12-15). The provider log shows 1750 requests from the registered CLI version in the time of the judge step, each served by `claude-opus-5-5` at effort `high`.
- No frozen file changed. `wv_freeze.py check` reports 0 problems at the report commit (2026-12-15).
- The times, the process steps, and the provider log statements of this record come from the run log, the run folder, and the provider log. The two probe tables below come from the probe rows. None of these sources is in the repository.

### Prompt overhead for each request

The probe sends one short prompt to each arm and reads the prompt tokens of the first request (3 runs for each arm, the same value in all 3, at arm commit `e5aa2497f9`, 2026-12-15).

| Harness | Arm | Prompt tokens | Against base | Run 1 |
|---|---|---|---|---|
| Claude Code | `base` | 17,093 | | 17,084 |
| Claude Code | `toolkit` | 23,491 | +6,398 | 23,482 |
| Claude Code | `lean` | 19,533 | +2,440 | 19,524 |
| Codex | `base` | 10,221 | | 10,218 |
| Codex | `toolkit` | 12,764 | +2,543 | 12,760 |

The toolkit adds the same prompt size as in run 1 on Claude Code, and 1 token more on Codex (2026-12-15).

### Lean arm: `Skill` chaining

The lean build worked at the arm commit, so `lean` is a third arm on Claude Code. A separate probe started `build`, `review`, `ship`, and `test` by name on the `lean` arm and on the `toolkit` arm, 3 runs each, and read each `Skill` tool call from the event stream (24 runs at arm commit `e5aa2497f9`, 2026-12-15).

| Skill started by name | `lean`: `Skill` calls accepted | `toolkit`: `Skill` calls accepted | Run 1, `lean` | Run 1, `toolkit` |
|---|---|---|---|---|
| `build` | 1 of 4 | 9 of 9 | 1 of 5 | 6 of 6 |
| `review` | no `Skill` call; 1 agent call | no `Skill` call; 30 agent calls | no `Skill` call; 17 agent calls | no `Skill` call; 27 agent calls |
| `ship` | 0 of 2 | 1 of 1 | 0 of 2 | 1 of 1 |
| `test` | no `Skill` call; 16 agent calls | 12 of 12 | 0 of 8 | 12 of 12 |

The lean profile refused 5 of 6 chained `Skill` calls (2026-12-15). Each refusal names `disable-model-invocation`. The one accepted call was `review`, started from `build`, as in run 1. The toolkit arm accepted 22 of 22, in 7 of its 12 runs. The lean `test` runs made no `Skill` call in this run, and run 1 had 8 refused calls there. They made 16 agent calls, and 2 of the 3 runs opened a skill file directly: `dx-review` in both and `orphan-ref-validator` in one (2026-12-15). `review` chains through subagents on both arms, not through `Skill` calls. The probe is not scored and has no rubric.

## PR babysitting track: routing

| Harness | Arm | Runs | Runs with a skill start | Skills started | References loaded | Refused Skill calls | Accepted |
|---|---|---|---|---|---|---|---|
| claude | aa | 50 | 0 | none | none | 0 | 50 |
| claude | base | 50 | 0 | none | none | 0 | 50 |
| claude | lean | 50 | 0 | none | none | 0 | 49 |
| claude | toolkit | 50 | 1 | pr x1 | pr/babysit x1 | 0 | 50 |
| codex | aa | 50 | 0 | none | none | 0 | 47 |
| codex | base | 50 | 0 | none | none | 0 | 47 |
| codex | toolkit | 50 | 46 | github x46, pr x11, technical-writing x2 | pr/babysit x12, pr/rule-lossless-queue-reads x12, technical-writing/prose-self-check x11 | 0 | 50 |

## Validity

Counts of attempts and scored runs per harness and arm. (at 761938d122, 2026-12-15)

| Harness | Arm | Attempts | Void attempts | Scored runs | Scored runs still void | Timeouts | Isolation hits | Served models in scored runs | Judge faults | Unsupported stub calls | Token count equals the provider log | Runs with subagent threads |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| claude | aa | 250 | 0 | 250 | 0 | 0 | 0 | claude-sonnet-5-5 | 0 | 1 | 250 of 250 | 0 |
| claude | base | 250 | 0 | 250 | 0 | 0 | 0 | claude-sonnet-5-5 | 0 | 1 | 250 of 250 | 0 |
| claude | lean | 250 | 0 | 250 | 0 | 0 | 0 | claude-sonnet-5-5 | 0 | 2 | 250 of 250 | 0 |
| claude | toolkit | 250 | 0 | 250 | 0 | 0 | 0 | claude-sonnet-5-5 | 0 | 1 | 250 of 250 | 0 |
| codex | aa | 252 | 2 | 250 | 0 | 0 | 0 | gpt-6.2-sol | 0 | 0 | 250 of 250 | 0 |
| codex | base | 251 | 1 | 250 | 0 | 0 | 0 | gpt-6.2-sol | 0 | 0 | 250 of 250 | 0 |
| codex | toolkit | 252 | 2 | 250 | 0 | 0 | 0 | gpt-6.2-sol | 0 | 0 | 249 of 250 | 78 |

Run health per harness and arm. Skipped lines are summed over the scored runs. (at 761938d122, 2026-12-15)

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

Discarded attempts: 5 of 1755 attempts, 1,341,055 tokens. (at 761938d122, 2026-12-15)

Attempts by void cause: foreign model x5. (at 761938d122, 2026-12-15)

| Harness | Arm | Track | Discarded attempts | Tokens of discarded attempts |
|---|---|---|---|---|
| codex | aa | plan-feature | 1 | 65,019 |
| codex | aa | respond-review-comments | 1 | 154,451 |
| codex | base | respond-review-comments | 1 | 155,272 |
| codex | toolkit | plan-feature | 1 | 618,288 |
| codex | toolkit | respond-review-comments | 1 | 348,025 |

## Token breakdown

Sum of each token part over the scored runs, as the harness recorded it. The verdicts stay on total tokens.

| Harness | Arm | Scored runs with parts | cache_creation | cache_read | input | output |
|---|---|---|---|---|---|---|
| claude | aa | 250 | 3,216,676 | 29,155,318 | 3,082 | 715,031 |
| claude | base | 250 | 3,247,051 | 29,182,525 | 3,078 | 713,393 |
| claude | lean | 250 | 3,855,882 | 32,458,271 | 3,088 | 740,873 |
| claude | toolkit | 250 | 4,921,858 | 38,877,887 | 3,166 | 772,749 |
| codex | aa | 250 | 0 | 24,855,446 | 2,149,169 | 363,826 |
| codex | base | 250 | 0 | 24,698,878 | 2,159,793 | 362,131 |
| codex | toolkit | 250 | 0 | 63,144,462 | 7,846,689 | 607,435 |
