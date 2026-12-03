# SWE-bench Verified: bare Claude Code against Claude Code with project-toolkit (2026-11-29)

Date: runs on 2026-11-28 and 2026-11-29 (UTC). 514 runs in 17 arms. Claude Code 2.1.332, claude-sonnet-5-5.

- Availability: the shipped toolkit tree (2bec8b73e2, 2026-11-28) lists 67 of 104 skill descriptions on a fresh install. 37 skills show a name only.
- Activation: 0 of 330 runs served only by claude-sonnet-5-5 made a `Skill` or `Agent` call, across 11 toolkit arms. All 62 `Skill` and 3 `Agent` calls came from messages served by another model.
- Effectiveness and cost: the data show no consistent resolve change. On the clean hard slice a toolkit arm differs from a bare run by -3 to +3 tasks of 42, and the two bare runs differ by 2. Median tokens per task rise to 2.06x to 2.72x bare on the hard slice and to 2.02x and 3.22x bare on the 40-instance slice.

## Status of this report

This is a measurement report. No thresholds were registered before the runs, so it gives no gate verdict. It is the baseline for the paired re-evaluation tracked in #7914. Refs #7914.

## Method

- Dataset: SWE-bench Verified, test split, 500 instances.
- Slice `ids40`: 40 instances, drawn with seed 20261128, with every ">4 hours" instance excluded. 3 of the 40 are labeled "1-4 hours".
- Slice `hard45`: every instance labeled "1-4 hours" (42) or ">4 hours" (3), 45 in all.
- The two lists share 3 instances: `django__django-13212`, `django__django-13837`, `sphinx-doc__sphinx-11510`.
- Agent: Claude Code 2.1.332, headless `claude -p`, requested model `claude-sonnet-5-5`, `--effort high`. `WebFetch` and `WebSearch` were disabled. One prompt per instance: the issue text plus a fixed instruction to edit files and stop.
- Isolation: each run had its own home and config directory. The workspace was a copy of the instance image's `/testbed` with no git history. A sibling container with no network ran the tests.
- Grader: swebench 5.0.2, the official harness. A gold-patch check resolved 3 of 3 instances.
- Toolkit tree: `src/claude` at 2bec8b73e2 (2026-11-28), loaded with `--plugin-dir`.
- Candidate tree: 66 skills at 66176c3965 (2026-11-28), an unmerged evaluation input.
- Runs: one per arm per instance, except the hard slice, which has two bare runs (A and B).
- 482 of the 514 runs were graded. The 32 runs in `act-toolkit-rules`, `act-trim`, `act-trim-rules`, and `pilot-forced` were not graded.
- `act10` is a 10-instance subset of `ids40` used for activation checks. `pilot2` is the first two `hard45` instances.

Arms. Run dates 2026-11-28 and 2026-11-29. Toolkit tree `src/claude` at 2bec8b73e2 (2026-11-28), candidate tree at 66176c3965 (2026-11-28). "Listed" is the number of toolkit entries that kept a description, from the `skill_listing` attachment in each run transcript. "Rules" means rule files were copied into the run's config directory by hand. "Template" means an instruction template was installed as the user instruction file. "Forced" means the prompt began with `/project-toolkit:autoplan`. Arms with `-sol` are the runs served only by another model; see "Serving model".

| Arm | Slice | Runs | Listed | Rules | Template | Forced |
|---|---|---|---|---|---|---|
| `bare` | ids40 | 40 | none | no | no | no |
| `toolkit` | ids40 | 40 | 67 of 104 | no | no | no |
| `everything40` | ids40 | 40 | 104 of 104 | yes | yes | no |
| `everything40-sol` | ids40 | 25 | 104 of 104 | yes | yes | no |
| `act-toolkit-rules` | act10 | 10 | 67 of 104 | yes | no | no |
| `act-trim` | act10 | 10 | 10 of 10 | no | no | no |
| `act-trim-rules` | act10 | 10 | 10 of 10 | yes | no | no |
| `pilot-forced` | pilot2 | 2 | 67 of 104 | yes | no | yes |
| `hard-bare-a` | hard45 | 45 | none | no | no | no |
| `hard-bare-b` | hard45 | 45 | none | no | no | no |
| `hard-toolkit-rules` | hard45 | 45 | 67 of 104 | yes | no | no |
| `hard-toolkit-rules-full` | hard45 | 45 | 104 of 104 | yes | no | no |
| `hard-forced-autoplan` | hard45 | 45 | 67 of 104 | yes | no | yes |
| `hard-everything` | hard45 | 45 | 104 of 104 | yes | yes | no |
| `hard-everything-sol` | hard45 | 16 | 104 of 104 | yes | yes | no |
| `hard-candidate66` | hard45 | 45 | 66 of 66 | yes | yes | no |
| `hard-candidate66-sol` | hard45 | 6 | 66 of 66 | yes | yes | no |

- `hard-toolkit-rules-full`, `hard-everything`, and `everything40` set `SLASH_COMMAND_TOOL_CHAR_BUDGET=80000`, so all 104 descriptions are listed (2bec8b73e2, 2026-11-28).
- `act-trim` and `act-trim-rules` use a trimmed 10-skill catalog. No commit for its source is in the run records, the run logs, or the notes in the local run folder (searched by name for the catalog folder and for a commit near it). The source commit is not known.
- The `toolkit` arm record has no `rules`, `template`, or prompt keys. Its flags in the table come from the transcripts: none of its 40 transcripts holds the rule-file text, the instruction-template text, or a slash command, and all 40 hold 104 toolkit entries in the listing (2bec8b73e2, 2026-11-28). The script checks the same three markers in every arm and they agree with the recorded flags in all 17 arms.

## Serving model

The requested model was `claude-sonnet-5-5` in every run. Some requests were served by `gpt-6.2-sol`.

- Window: the model gateway answered 41 Sonnet requests with a 429 between 11:43Z and 12:50Z on 2026-11-28. In that window the client sent requests for `gpt-6.2-sol`. The count of 41 comes from the gateway log. This report does not recompute it. What made the client switch is not known.
- Detection: each assistant message in a transcript records the model that served it. The client's run summary does not show it. The script reads that field from every message.
- Transcript window: 876 messages were served by `gpt-6.2-sol`. The first is at 11:43Z and the last at 12:49Z on 2026-11-28, which matches the gateway window.
- Affected runs: 47 runs were served only by `gpt-6.2-sol`. 8 runs were mixed: some turns on each model.
- Separation of the 47 runs: they sit in their own arms: `everything40-sol` (25), `hard-everything-sol` (16), `hard-candidate66-sol` (6). The same instances were run again on Sonnet in the base arms.
- Mixed runs stay in their arm: `hard-toolkit-rules` 2, `hard-toolkit-rules-full` 3, `hard-forced-autoplan` 2, `hard-bare-a` 1. They cover 3 instances: `scikit-learn__scikit-learn-25102`, `sympy__sympy-13878`, `sympy__sympy-16597`. The `hard-bare-a` mixed run is the timed-out `sympy__sympy-16597` run, with 7 of its 23 messages on `gpt-6.2-sol`.
- Hard-slice tables give counts on all 45 instances and on the 42 instances where every Sonnet arm was served only by Sonnet ("clean 42").
- Cost: the client priced every turn as the requested model. `cost_usd` in `runs.json` is null for any run with a turn on another model. Dollar figures for the `-sol` arms are not reported.

## Activation

Counted from `tool_use` blocks named `Skill`, `Agent`, or `Task` in the transcripts, once per block id. Runs 2026-11-28 and 2026-11-29.

| Serving model | Runs with the toolkit loaded | Runs with a Skill call | Runs with an Agent call |
|---|---|---|---|
| claude-sonnet-5-5 only | 330 | 0 | 0 |
| gpt-6.2-sol for some or all turns | 54 | 51 | 3 |

The 54 runs are 47 served only by `gpt-6.2-sol` (47 with a Skill call) and 7 mixed runs (4 with a Skill call). Counted per message, the transcripts hold 62 `Skill` blocks and 3 `Agent` blocks. All of them are in messages served by `gpt-6.2-sol`. No message served by `claude-sonnet-5-5` holds one. The three bare arms (130 runs) hold none.

Skills called: `build` 51 times (once in each of the 51 runs with a Skill call), `github-url-intercept` 5, `autoplan` 4, `pre-mortem` 2.

Per configuration, runs served only by claude-sonnet-5-5 (runs 2026-11-28 and 2026-11-29; each arm uses `src/claude` at 2bec8b73e2 (2026-11-28), except the candidate tree at 66176c3965 (2026-11-28) and the trimmed catalog):

| Configuration | Arms | Runs | Skill calls | Agent calls |
|---|---|---|---|---|
| Toolkit as shipped, 67 of 104 descriptions | `toolkit` | 40 | 0 | 0 |
| Same plus rule files | `act-toolkit-rules`, `hard-toolkit-rules` | 10 + 43 | 0 | 0 |
| 10-skill catalog | `act-trim` | 10 | 0 | 0 |
| 10-skill catalog plus rule files | `act-trim-rules` | 10 | 0 | 0 |
| 104 of 104 descriptions plus rule files | `hard-toolkit-rules-full` | 42 | 0 | 0 |
| Forced `/project-toolkit:autoplan` | `hard-forced-autoplan`, `pilot-forced` | 43 + 2 | 0 | 0 |
| 104 of 104 plus rule files plus template | `everything40`, `hard-everything` | 40 + 45 | 0 | 0 |
| Candidate 66 skills plus rule files plus template | `hard-candidate66` | 45 | 0 | 0 |
| Total | 11 arms | 330 | 0 | 0 |

Runs with a Skill call by `gpt-6.2-sol`: `everything40-sol` 25 of 25, `hard-everything-sol` 16 of 16, `hard-candidate66-sol` 6 of 6, and 4 of the 7 mixed runs. The `-sol` runs took more turns. Median turns were 17 against 4 (`everything40-sol` against `bare`, same instances), 25 against 6 (`hard-everything-sol` against both bare runs), and 33 against 7 (`hard-candidate66-sol` against both bare runs). Over the 46 `-sol` runs with a turn count the median is 21.

### Forced router

The forced arm starts every run with `/project-toolkit:autoplan`. In `hard-forced-autoplan`, 43 runs were served only by Sonnet. The router skill loaded in all 43. A run names a tier when its text holds "Trivial tier", "Standard tier", "tier: Trivial", or "classified as a Trivial". By that rule 22 runs named the Trivial tier, 14 named the Standard tier, and 7 named no tier. The count depends on the rule: a case-sensitive match on "Trivial tier" and "Standard tier" gives 16, 14, and 13. No Sonnet-only run in the forced arms (43 + 2 pilot) made a further `Skill` or `Agent` call.

<!-- citation-freshness: ignore -- dated report; the line numbers describe 2bec8b73e2 and df26bfb752, not HEAD -->
`src/claude/skills/autoplan/SKILL.md:139` and line 140, identical at 2bec8b73e2 (2026-11-28) and at df26bfb752 (2026-11-29):

```text
| Trivial | One known file, no new capability, no contract change | Fix, test, commit |
| Standard | Bounded change, existing capability surface | /build then /test then /review then /ship |
```

The Trivial tier sends the task to "Fix, test, commit" with no skill. The Standard tier names `/build`, `/test`, `/review`, and `/ship`. The 14 Standard runs did not call any of them.

## Resolved tasks

Grades come from the swebench harness reports. One `toolkit` instance, `scikit-learn__scikit-learn-14710`, was an error in the first grading run (a container conflict) and resolved on a second grading run. It counts as resolved. Runs 2026-11-28 and 2026-11-29.

### Slice ids40 (40 instances)

Runs 2026-11-28 and 2026-11-29, toolkit tree `src/claude` at 2bec8b73e2 (2026-11-28). Description counts are from that tree.

| Arm | What was loaded | Resolved of 40 |
|---|---|---|
| `bare` | nothing | 34 |
| `toolkit` | plugin only: 67 of 104 descriptions, no rule files, no template | 34 |
| `everything40` | 104 of 104 descriptions, rule files, instruction template | 35 |

Paired, as "arm only / other only" on the 40 instances: `toolkit` against `bare` 2 / 2, `everything40` against `bare` 2 / 1, `everything40` against `toolkit` 2 / 1. This is the only one-variable comparison: `toolkit` against `bare` changes only the plugin. `everything40` changes three things at once. This slice has no second bare run, so it has no measured noise floor. All 40 `everything40` runs were served only by Sonnet and made 0 Skill calls. No arm on this slice has an error, an empty patch, or a timeout.

`everything40-sol` resolved 21 of 25. On the same 25 instances `bare` and `toolkit` each resolved 22, with 1 / 2 against each. The model, the 429 window, and the skills all differ from the bare runs, so these numbers do not isolate the skills.

### Slice hard45 (45 instances)

Runs 2026-11-28 and 2026-11-29, toolkit tree `src/claude` at 2bec8b73e2 (2026-11-28), candidate tree at 66176c3965 (2026-11-28). Description counts are from those trees.

Every toolkit arm on this slice had rule files copied in by hand. The bare arms had none. So no hard-slice pair changes one variable.

| Arm | What was loaded | Resolved of 45 | Resolved of clean 42 |
|---|---|---|---|
| `hard-bare-a` | nothing | 32 | 30 |
| `hard-bare-b` | nothing | 30 | 28 |
| `hard-toolkit-rules` | 67 of 104 descriptions, rule files | 29 | 27 |
| `hard-toolkit-rules-full` | 104 of 104 descriptions, rule files | 31 | 29 |
| `hard-forced-autoplan` | 67 of 104 descriptions, rule files, forced router | 33 | 30 |
| `hard-everything` | 104 of 104 descriptions, rule files, template | 30 | 27 |
| `hard-candidate66` | candidate 66 skills, rule files, template | 33 | 31 |

Noise floor: the two bare runs disagree on 4 instances (A only 3, B only 1), on the 45 and on the clean 42.

Paired counts on the clean 42, as "arm only / bare only":

| Arm | Against bare A | Against bare B |
|---|---|---|
| `hard-toolkit-rules` | 1 / 4 | 1 / 2 |
| `hard-toolkit-rules-full` | 3 / 4 | 2 / 1 |
| `hard-forced-autoplan` | 4 / 4 | 3 / 1 |
| `hard-everything` | 1 / 4 | 1 / 2 |
| `hard-candidate66` | 3 / 2 | 4 / 1 |

Net resolved difference from a bare run, on the clean 42: -3 to +3 tasks (against bare A: -3, -1, 0, -3, +1 in the table order above; against bare B: -1, +1, +2, -1, +3). The two bare runs differ by 2 net and 4 discordant. Discordant counts against bare A run from 5 to 8 and against bare B from 3 to 5. With one run per toolkit arm, these data do not separate an effect from noise, and they show no consistent direction.

No graded run on this slice has an error. Every `hard45` arm with 45 runs has no empty patch. Three graded hard-slice runs hit the 2,400 s limit and were graded on the patch they left: `hard-bare-a` on `sympy__sympy-16597` (not resolved), `hard-everything` on the same instance (resolved), and `hard-everything-sol` on `astropy__astropy-13579` (not resolved, empty patch).

`gpt-6.2-sol` runs on the same slice, each with a Skill call: `hard-everything-sol` resolved 9 of 16, where bare A resolved 12 and bare B 13 of the same 16 (arm only 0, bare only 3 and 4). `hard-candidate66-sol` resolved 3 of 6, where both bare runs resolved 4. These do not isolate the skills.

## Tokens and cost

Tokens per task is input + output + cache creation + cache read from the run's `usage` record. Medians cover every run with a usage record, including mixed runs, because the token counts are real. Four timed-out runs have no usage record: one each in `hard-bare-a`, `hard-everything`, `hard-everything-sol`, and `act-trim-rules`. Runs 2026-11-28 and 2026-11-29.

Slice hard45:

| Arm | Runs with usage | Median tokens per task | Min | Max | Against bare A | Against bare B |
|---|---|---|---|---|---|---|
| `hard-bare-a` | 44 | 190,409 | 55,974 | 1,014,775 | 1.00x | 1.09x |
| `hard-bare-b` | 45 | 173,939 | 32,478 | 655,255 | 0.91x | 1.00x |
| `hard-toolkit-rules` | 45 | 400,424 | 39,497 | 2,159,091 | 2.10x | 2.30x |
| `hard-toolkit-rules-full` | 45 | 427,084 | 193,728 | 1,833,938 | 2.24x | 2.46x |
| `hard-forced-autoplan` | 45 | 517,634 | 210,552 | 1,919,327 | 2.72x | 2.98x |
| `hard-everything` | 44 | 434,924.5 | 127,514 | 3,843,776 | 2.28x | 2.50x |
| `hard-candidate66` | 45 | 392,044 | 175,787 | 1,944,337 | 2.06x | 2.25x |

Slice ids40:

| Arm | Runs with usage | Median tokens per task | Min | Max | Against bare |
|---|---|---|---|---|---|
| `bare` | 40 | 86,930 | 48,672 | 363,568 | 1.00x |
| `toolkit` | 40 | 175,409.5 | 92,307 | 739,286 | 2.02x |
| `everything40` | 40 | 280,207.5 | 143,182 | 907,289 | 3.22x |

Dollars, turns, and cached reads, runs 2026-11-28 and 2026-11-29. "Dollars, clean 42" sums `cost_usd` over the clean 42 instances, where every run was served only by Sonnet. It can be recomputed from `runs.json`. Dollar totals over all 45 runs are not given, because the client priced the mixed runs as Sonnet and `runs.json` leaves them null. "Cache read per turn" is `cache_read_input_tokens / num_turns`: the first number is the mean over runs, the second is the total over total turns.

| Arm | Dollars, clean 42 | Against bare A | Median turns | Cache read per turn |
|---|---|---|---|---|
| `hard-bare-a` | $4.37 | 1.00x | 8 | 21,631 / 23,269 |
| `hard-bare-b` | $4.49 | 1.03x | 7 | 21,973 / 23,197 |
| `hard-toolkit-rules` | $8.92 | 2.04x | 9 | 43,109 / 46,515 |
| `hard-toolkit-rules-full` | $9.03 | 2.07x | 8 | 47,212 / 48,995 |
| `hard-forced-autoplan` | $11.57 | 2.65x | 9 | 52,422 / 55,202 |
| `hard-everything` | $10.25 | 2.35x | 8 | 48,540 / 53,329 |
| `hard-candidate66` | $8.15 | 1.86x | 8 | 42,757 / 45,391 |

| Arm | Dollars, 40 runs | Against bare | Median turns | Cache read per turn |
|---|---|---|---|---|
| `bare` | $2.26 | 1.00x | 4 | 17,327 / 18,203 |
| `toolkit` | $3.95 | 1.75x | 5.5 | 27,931 / 29,494 |
| `everything40` | $6.51 | 2.88x | 6 | 40,294 / 42,146 |

Median turns stay at 7 to 9 on the hard slice and rise from 4 to 5.5 and 6 on ids40. The cached context read per turn about doubles on the hard slice (23k to 45k-55k, total over total turns) and rises from 17k to 28k and 40k on ids40 (mean over runs). The pattern fits passive context carried on every turn more than extra work. This report did not isolate that cause.

## Skill listing

The listing check reads the `skill_listing` attachment that Claude Code puts in the session transcript. That attachment is what the model receives. The check counts its characters, the entries that start with `- project-toolkit:`, and the entries that kept a `: description`. Exit code 1 means at least one toolkit entry lost its description. Rows 1 to 3 read the attachment from run transcripts (2026-11-28); their Exit value is derived from the counts, not observed from a checker run. Rows 4 and 5 are one headless call each, run on 2026-11-29, with the Exit value the checker returned.

| Tree | Commit | Listing chars | Toolkit entries | With description | Exit |
|---|---|---|---|---|---|
| `src/claude`, as run | 2bec8b73e2 (2026-11-28) | 29,983 | 104 | 67 | 1 |
| Candidate | 66176c3965 (2026-11-28) | 29,219 | 66 | 66 | 0 |
| `src/claude` with `SLASH_COMMAND_TOOL_CHAR_BUDGET=80000` | 2bec8b73e2 (2026-11-28) | 41,576 | 104 | 104 | 0 |
| `origin/main` | 33db55ac7b (2026-11-28) | 29,951 | 104 | 67 | 1 |
| `origin/main` | 26bcb3c068 (2026-11-29) | 29,951 | 104 | 67 | 1 |

Both `origin/main` rows (33db55ac7b, 2026-11-28 and 26bcb3c068, 2026-11-29) lost the same 37 descriptions. The as-run row (2bec8b73e2, 2026-11-28) also lost 37 (104 minus 67). No other plugin was installed in any of the five measurements.

## Host network check

The scan covered the `Bash` commands in every run transcript: 3,777 commands in 514 runs. It looked for `curl`, `wget`, `gh api|pr|issue|repo|search`, `git clone|fetch|pull|ls-remote`, `pip install|download`, `urllib.request`, `requests.get`, and any URL.

- Outside a `docker exec`: 0 matches for those tools.
- Inside a `docker exec`, in the container with no network: 2 matches. Both are `pip download django==3.0` in two runs on `django__django-10554`. Both returned "No matching distribution found".
- URL only: 6 commands in 5 runs. Each URL sits in source text or a test script that the run wrote or printed.

No run fetched anything from the host. The scan reads commands. It is not a packet capture, and no firewall log was read. `WebFetch` and `WebSearch` were disabled by flag.

## Limits

- One model and one effort level: claude-sonnet-5-5 at high effort, headless, one prompt per instance. Other Claude models were not run.
- n is 45 and 40. One task is 2.2 and 2.5 points. The two bare runs differ on 4 of 45 tasks, and toolkit arms differ from a bare run by up to 3 tasks net.
- One run per toolkit arm. The hard slice has two bare runs. The ids40 slice has one.
- The benchmark scores bug fixes against hidden tests. It does not score review, PR, or ship work.
- The agent ran on the host with network access. Only the test container had none. The network check above reads commands only.
- Hard-slice toolkit arms had rule files copied in by hand and the bare arms had none. Only `toolkit` against `bare` on ids40 changes one variable.
- Runs served by another model are separated, not repaired. Mixed runs stay in their arms. The clean 42 view leaves them out.
- Every resolve and cost number describes `src/claude` at 2bec8b73e2 (2026-11-28). `origin/main` at 33db55ac7b (2026-11-28) has 18 more commits. One of them, 9ae159bdf5 (2026-11-28, PR #7730), changes the always-on rule set from `builder-ethos.md`, `universal.md`, `voice.md` (33,725 bytes at 2bec8b73e2) to `core.md`, `universal.md` (15,906 bytes at 33db55ac7b). Cost was not measured on that tree. The listing was: see "Skill listing".
- The runner and analysis scripts are not in this repository. This report cannot be reproduced from the repository alone. The data files below are the durable record.
- The `act10` and `pilot2` runs were not graded.
- The count of 41 rejected requests, the draw seed 20261128, and the slice labels were taken from the run notes and the dataset file. The script did not recompute the 41 or the seed.

## Data

Folder: `evals/reports/swe-bench-verified-toolkit-ab-2026-11-29/`. All values were recomputed from the raw run files, the grade reports, and the run transcripts. The folder holds no patches, prompts, file lists, paths, or durations.

- `runs.json`: 514 rows, one per run, JSON array, sorted by arm and instance id. Fields: `arm`, `instance_id`, `slice` (`ids40`, `hard45`, `act10`, `pilot2`), `resolved` (true, false, or null when not graded), `tokens_per_task`, `input_tokens`, `output_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens`, `num_turns`, `cost_usd` (null when any turn was served by another model, or the run has no cost record), `serving_models` (sorted model names seen in the transcript), `skill_calls`, `agent_calls`, `is_error`, `timed_out`. Usage and turn fields are null for the 4 timed-out runs with no usage record.
- `arms.json`: 17 rows, one per arm. Fields: `arm`, `slice`, `runs`, `requested_model`, `effort`, `toolkit_loaded`, `toolkit_tree` (path, commit, ISO date), `descriptions_listed`, `rule_files_copied`, `instruction_template`, `forced_skill_prompt`, `listing_char_budget_env`, `runs_by_serving_class`, `runs_graded`, `runs_resolved`.
- `ids40.json`: the 40 instance ids of slice `ids40`.
- `ids_hard45.json`: the 45 instance ids of slice `hard45`.
- `listing.json`: 5 rows. Fields: `tree`, `commit`, `commit_date`, `listing_chars`, `toolkit_entries`, `entries_with_description`, `checker_exit_code`, `source`.
