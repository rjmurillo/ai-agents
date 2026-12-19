# Workflow value: toolkit against base on daily non-bug-fix tasks: record

Protocol frozen at commit 110cf2e144. Arm commit e5aa2497f9. Date 2026-12-15.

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
