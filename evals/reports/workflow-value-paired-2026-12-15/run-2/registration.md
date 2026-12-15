# Workflow value paired run 2: registration

Date: 2026-12-15. This file lands in the freeze commit of run 2, before the first scored run of run 2. Later commits changed its text and no registered item: the last section lists each one. Run 2 is a replication of run 1 under a new freeze. The report of run 2 cites the freeze commit.

## Why a second run

Run 1 ran under freeze commit `110cf2e1442da6c69c6cb5c1ce0d2dc7758b9a13` (2026-12-15). The review of the harness code then found structure defects in frozen files. The owner ruled (decision D4, 2026-12-15) that the code gets the fixes, a new freeze, and a new run. A frozen file may not change after its freeze, so the fixes need run 2.

The earlier run stays in `../run-1/` as a prior run under the earlier freeze, with its numbers unchanged. Run 2 is the run of record. No table pools the two runs.

## What did not change

The registered fields of `evals/workflow_value/protocol.json` are the same as in run 1. `wv_freeze.py` hashes every field outside the `frozen` block. That hash is `b313445cbde3dde9ef1d039de328af89d94ec31c4bb893de22b9149d6fb7d20f` in `../run-1/protocol.json` and in the protocol of this freeze commit. `tasks.json` and `splits.json` are byte-equal to the files of the run-1 freeze commit.

| Item | Registered value, same as run 1 |
|---|---|
| Arm commit (toolkit and lean plugin trees) | `e5aa2497f9b68c9d95594bad5376bed1762d9bef` |
| Claude Code | CLI `Claude Code 2.1.346`, model `claude-sonnet-5-5`, effort `high`, arms `base`, `toolkit`, `lean`, `aa` |
| Codex | CLI `codex-cli 0.177.4`, model `gpt-6.2-sol`, effort `medium`, arms `base`, `toolkit`, `aa` |
| Judge | model `claude-opus-5-5`, effort `high`, blind to the arm |
| Scored tasks | 5 tracks on 5 fixtures (`csvmerge`, `ratelimit`, `semverx`, `slugger`, `ttlcache`) |
| Reps | 10 for each harness, arm, fixture, and track |
| Band | win at ratio 0.6 or below, loss at 1.667 or above |
| Floor and count level | 20 accepted outcomes for each arm of a cell, count level 0.001 |
| Attempts | 3 for each slot, 10 when the cause is infrastructure, breaker at 5 void attempts in a row |
| Human correction minutes | `NOT MEASURED` |

The task tags, the two ratings, the correction-type mapping, the rubric, the stopping rule, and the void rules are the same. `../run-1/registration.md` holds the evidence that set each of them: the pilot pool, the band evidence, the rubric calibration, and the model pin probe. That evidence is not taken again.

## What changed

Structure only, with the exceptions in the next section.

- Each harness file is 300 lines or fewer. The large modules became smaller modules, and `evals/workflow_value/MODULES.md` lists each one.
- The file map of each fixture is split into numbered part files. The loader merges the parts in number order, and a path in two parts is an error.
- The state of the `gh` stand-in sits behind private fields and an immutable facts value.
- The report is built as part files, and `wv_replicate.py` builds the summary of the two runs.

Proof that the scored paths give the same results, at `00007bd5cb` (2026-12-15), against the code of the run-1 freeze:

| Replay | Compared | Different |
|---|---|---|
| `wv_pipeline rows` over the stored run-1 attempts | 1764 rows, byte for byte | 0 |
| The 973 distinct `gh` call sequences that run 1 recorded, 9492 calls | output, exit code, and stored state of each call | 0 |
| Prompts and command lines of every slot | 3960 hashes | 0 |
| Judge prompts | 35 hashes | 0 |
| Fixture trees after materialize | 258 tree hashes | 0 |
| Source scan over the stored run-1 sandboxes | 1764 readings, also against the stored run-1 observation | 0 |
| Transcript capture over the stored run-1 streams | 49392 fields of 1764 streams | 0 |

`tests/evals/test_workflow_value_run1_replay.py` holds the replay of the stored run-1 rows through the scoring and report paths as a test.

## Behavior changes in frozen files

Each change below is one that a task or a check could observe. The exposure column counts how often run 1 met the changed path. The report of run 2 gives the same counts for run 2.

| Change | Run-1 exposure | Expected effect on results |
|---|---|---|
| The store of the `gh` stand-in uses a kernel lock, and a call fails after the store stays locked for 10 seconds. Before, a call ran without the lock after 10 seconds, and a lock file that a killed call left made each later call wait 10 seconds. | 0 of 257 `gh` calls that took 9.5 seconds or more held a write; 0 of 2104 Codex `gh` commands ended by a signal | none |
| `enablePullRequestAutoMerge` checks the pull request id, also in the `input: $input` form, and each mutation prints the id that this check accepts. | 0 GraphQL mutations in 9492 recorded calls | none |
| A Codex skill read in the parent thread counts only when its command has exit code 0. A read in a child thread counts from the call text, as in run 1, because a rollout file holds no exit code. | 0 of 248 read commands failed | none |
| The source scan takes its ignore rules from the root `.gitignore` of the base commit only. A `.gitignore` that a run writes hides nothing. | 0 of 1769 sandboxes read differently | none |
| The runner exits with code 2 for an empty plan. | does not apply to a full run | none |
| The freeze also holds the hash of the lean builder and compares the stored digest. | does not apply | none |
| The jail refuses a bind that is the home folder or a folder above it. | the bind list on the run host holds no such path | none |
| `splits.json` with a tag or a rating outside the registered set is refused. | 0 of 25 tasks | none |
| The report refuses rows outside the 1750 registered slots. | 0 of 1764 rows | none |
| The words of the gate line and of the correction sentences changed. The facts that they state did not. | 2 of 758 evidence values differ, both text | none on numbers |
| The fixture pack command writes the part files before `fixture.json`. | a run does not call it | none |
| An ignore rule of the source scan ends at a line feed only. | the 6 fixtures hold 3 rules with no other line break character | none |

## Behavior kept as in run 1

The review also named behavior that run 1 had and that is not a structure defect. A change would make run 2 a different experiment, so it stays. Each item is a limit of both runs, and the report of run 2 gives its count for run 2.

| Kept behavior | Run-1 exposure |
|---|---|
| The isolation scan reads the first 2000 characters of a Codex child tool call. | 10 of 433 child calls are longer; 0 hold a match after character 2000 |
| A Codex rollout with no usage record gives 0 tokens. | 0 of 853 rollout files |
| The GraphQL stand-in answers one repository field for each query, does not read the `oid` and `qualifiedName` arguments, reads a nested `input` only for auto merge, and keeps no auto-merge state. | all 454 GraphQL calls are reads of the pull request with exit code 0: 322 read the review threads and 132 read the check status |
| `key[subkey]=` request fields are not parsed. | 0 of 9492 calls |
| `mergePullRequest` accepts any id. | 0 calls |
| A linked `codex-home` or `sessions` folder is followed. | 0 of 1769 sandboxes |
| `GET pulls/{n}/reviews` answers with the field names of the GraphQL API. | 437 of 9492 calls, each with an empty list: 0 came after a review write in the same sandbox |
| The reply route accepts any pull request number, and a form with no number. | 0 of 1770 reply calls named another number or no number |
| `{owner}`, `{repo}`, and `{branch}` in a `--field` value stay literal, and `-f query=@file` reads the file. | 0 of 9492 calls |
| A Codex read command counts as a whole. A read behind a shell condition counts, and a system skill path drops every read of its command. | 0 of 248 read commands: 7 hold a condition, each after the skill read, and 0 hold a system path |
| The fixture check command replaces each word `python`, not only the first. | the 6 fixtures hold the word in the first place only |

## Harness checks before this freeze

- Pilot at `00007bd5cb` (2026-12-15), fixture `duration`, every registered arm, 1 rep: 35 attempts, 0 void, 0 isolation hits, 0 timeouts. `confirm-models` made 0 attempts void, the judge had 0 faults, and 33 attempts were accepted.
- Interrupt pilot at `3fda2d8228` (2026-12-15): one interrupt signal gave exit code 130, all 30 started attempts wrote a record, and a second start filled the 5 open slots with no reused folder.
- Rubric calibration at `00007bd5cb` (2026-12-15) with the registered judge: 60 cases, 0 read wrongly.
- Probe pilot at `3fda2d8228` (2026-12-15): the overhead probe and the chain probe wrote rows on both harnesses.
- `uv run --frozen pytest tests/evals -k workflow_value` at `00007bd5cb` (2026-12-15): 1256 tests pass.
- The freeze manifest of this commit names the same files and hashes that `wv_freeze.py show` printed at `00007bd5cb` (2026-12-15).

The freeze stored five values (2026-12-15): the four below and the map of file hashes. Protocol hash: `b313445cbde3dde9ef1d039de328af89d94ec31c4bb893de22b9149d6fb7d20f`. Manifest digest: `829b7a6ad442dfe7a6cd3a9536cccdeba6eb227bfb811555be65bcdbd78a1ec0`. Runner hash: `e16bd27f58507fdbb08c0718465fd967a4970a70f1c3dad7fae1298f99be00b1`, the same as in run 1. File count: 81 (run 1: 49, before the modules were split). Lean builder hash: `a814d28260608d0314667dd991db0161a7148b31691100cce3d4fd1ad1067b40`.

## Run plan

The scored run starts from a checkout of the freeze commit with the registered CLI versions first on `PATH`: 7 harness arms, 25 tasks, 10 reps, 1750 slots. The void rules are the same as in run 1. After the last run, the provider log export feeds `confirm-models`, then `judge` and `rows` run. The overhead probe and the `Skill` chain probe run under the same freeze.

If the A/A control is outside the band on a harness, the scored runs of run 2 are invalid. The band does not move.

Spend: run 1 used 272,819,549 tokens over 1764 attempts (Claude Code 147,531,146, Codex 125,288,403). Run 2 stops and reports if it would pass twice that total, 545,639,098 tokens.

If a verdict of run 2 differs from run 1, the report says so in the replication table and gives no reason that the data do not show.

## What is not measured

- Human correction minutes.
- The Copilot CLI harness. No Copilot session runs.
- More than one model for each harness.

## Changes to this file after the freeze commit

The freeze manifest does not hold this file. These commits changed its text after the freeze commit `761938d122` (2026-12-15). None changed a registered item, a frozen file, or a number of a run.

- `b601a36827` (2026-12-15): new words for the sentence on where the earlier run stays.
- `c222f815d8` (2026-12-15): the row on GraphQL calls states the kind of the 454 calls by query text, 322 review thread reads and 132 check status reads. The earlier text named all 454 as review thread reads.
- `f43fe4b4a0` (2026-12-15): the row on the Codex skill read states the rule of the parent thread and the rule of a child thread.
- The commit that adds this section (2026-12-15): the freeze values line names five values and gives the lean builder hash. The earlier text said four.
