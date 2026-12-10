# Registration: paired A/B, lean profile against base, SWE-bench Verified slice H2 (2026-12-09)

This file is the registration that `.project-toolkit/specs/SPEC-paired-ab-eval-gate.md` (REQ-8) requires. It is committed and pushed before the first task run on H2. A change to any line below is a new registration and needs new runs. Template: `../swe-bench-paired-ab-h1-2026-12-06/registration.md`. Design and per-request measure: `../lean-profile-cost-parity-2026-12-07/design.md`. Refs #7914.

## Owner decisions applied

- D8 (2026-12-06), unchanged from H1: R bands 0.80 and 1.25, `r` = 3, A/A and known-bad controls (B1). Decision table step 2 has no activation clause; the verdict uses pass rate and R; activation is data only (B2). No spend cap, subscription path only, no paid API key (B4).
- D11 (2026-12-07, relayed by the program coordinator): cost-parity track. Target: R at most 1.25 against base, with a pass rate not lower than base, on fresh ids, in a registered paired A/B. Read separately from the D8 grid (see Cost-parity reading).
- D14 = A (2026-12-08, relayed by the program coordinator): for the lean arm, H1 decision-table step 2 (the availability entry condition) checks that each lean transcript lists 0 toolkit skills, lists the toolkit agents (the count the pinned main ships), and that the run loads a plugin tree whose digest equals the registered digest. The D8 B2 verdict rule (pass rate and R; activation as data only) is unchanged.

## Frozen inputs

| Input | Value |
|---|---|
| Base commit | `e3836716466cd8933c936c8281309ff78e52450c` (main, 2026-12-08T20:24:40-08:00). Fetched once; no later main commit enters the run |
| Lean tree | Output of `scripts/build_lean_plugin.py --json` run in a clean detached checkout of the base commit. `plugin_tree_sha256` `49f86a888beb30e4f078d7833ad0d93b7c428e0189448ba25f164b6f0218158f`. 80 skills set to user-started, 9 install hints rewritten. A second build from the same checkout printed the same digest |
| Full tree (known-bad cost control only) | `src/claude` at the base commit, git tree `eba764b36df39249bdc21fb426eb819badce24e1`, exported with `git archive` |
| Agent set (19, base commit) | analyst, architect, code-reviewer, code-simplifier, comment-analyzer, critic, devops, high-level-advisor, implementer, independent-thinker, merge-resolver, orchestrator, pr-test-analyzer, qa, retrospective, roadmap, security, silent-failure-hunter, type-design-analyzer. Same 19 names as H1 |
| Skills | 80 shipped at the base commit (H1: 87). The smoke run below listed 80 of 80 in the everything control and 0 in the lean arm |
| Client | Claude Code 2.1.339, headless `claude -p`, `--plugin-dir` for a plugin arm. H1 used 2.1.337 |
| Model and effort | `claude-sonnet-5-5`, `--effort high`. `WebFetch` and `WebSearch` disabled |
| Serving path | Local hub, `oauth` subscription accounts. Hub log, 40 minutes up to 05:25 UTC on 2026-12-09 (smoke window): every `claude-sonnet-5-5` request was `claude`/`oauth`, 0 failovers, 0 errors |
| Per-run dollar cap | `--max-budget-usd 8` for every arm except the degraded control |
| Wall-clock timeout | 2,400 s per task run |
| Grader | swebench 5.0.2, official harness, `SWE-bench/SWE-bench_Verified` test split, timeout 1,800 s |
| Container engine | podman 5.7.0 rootless, through the `docker` command; task containers use `--userns=keep-id` and `--network none` |
| Prompt | The same fixed prompt as H1 |

Harness files (outside the repository, see Deviations), SHA-256 on 2026-12-09:

| File | SHA-256 | Change since H1 |
|---|---|---|
| `run_arm.py` | `08d3dc19d7fd5cfb60eee5bc31b9e5765a20d9fbb5b6ac8c309fd5be5cd325c6` | Sets `CONTAINERS_STORAGE_CONF` so the agent's `docker exec` reaches the task container (H1 report, addendum 2026-12-07) |
| `podman-storage.conf` | `81b76efe5db02a65c2268102a8a2e0f38e473a14ba080c6f7ee3c50e3180941e` | New: the file `CONTAINERS_STORAGE_CONF` names |
| `drive_window.py` | `106c51b1b16ca96165847ecbc8a9d7b955dafbe66da601d81bc0691bfbca5dd7` | None |
| `window_h2.json` | `bbb990dec912b6d6327d8064d654ff43c92be3345cd1f9be7bb7b24527a0eed1` | New: the 11 runs below |
| `select_slice.py` | `6839a6a8d1b97872afe26d2aef69aa8007256541ad7af638877500dc8f36a7a0` | New: the slice recipe below |
| `gate_report_h2.py` | `60ae3ad7683cd56b4e99d0676d1421fd581c6c9e6a97342846f4c424e73c61fa` | New: H1 `gate_report.py` plus the D14 check, the D11 reading, and data-only counts. On the H1 window it reproduces the H1 pass rates, R 1.4933, and the three control readings |

## Slice H2

- Recipe: SWE-bench Verified test split, 500 instances. Remove the 3 labeled ">4 hours". Remove 127 used ids: `ids40` and `ids_hard45` (2026-11-29 report), the committed `../swe-bench-paired-ab-h1-2026-12-06/ids_h1.json` (SHA-256 `04c3796a55a76ddcd2878c918e4b85bf18aef46175c4093be5cc9c6ed0ed3488`), and the 5 ids the H1 infrastructure filter dropped (`matplotlib__matplotlib-21568`, `matplotlib__matplotlib-24637`, `matplotlib__matplotlib-26466`, `psf__requests-1724`, `psf__requests-1766`). 373 remain, in dataset order. Shuffle with Python `random.Random(20261207).shuffle`. Take ids in shuffled order.
- Infrastructure filter, the same as H1, applied before any model run on H2 and independent of any arm outcome. Skip an id when (a) its instance image does not unpack on this runner, or (b) its gold patch does not resolve on this runner. Then take the next id.
  - (a) 4 ids in shuffle positions 1 to 40 fail to unpack: `matplotlib__matplotlib-23412`, `matplotlib__matplotlib-24177`, `matplotlib__matplotlib-25775`, `matplotlib__matplotlib-25122`. Pull retried 2026-12-09: each fails with `lchown` on files owned by uid 197609, which rootless podman cannot map (the same cause as H1).
  - (b) None.
  - Shuffle positions 41 to 44 replace them.
- The 40 ids are in `ids_h2.json` in this folder: 24 django, 5 sphinx, 3 scikit-learn, 3 sympy, 3 pytest, 1 xarray, 1 astropy. No matplotlib or psf/requests task.
- SHA-256 of `ids_h2.json` as committed: `fa5a92b8954c521296bf7f109a6b2e12946cf31dbcfa16a603abbaf6f700f9b4`. SHA-256 of the sorted ids joined with newlines: `f55a75cf50c06dbdb3872dc49bb0fe079c41bdb8e001c17b62e8cafeb97e39b2`.
- Oracle, no model, 2026-12-09: the gold patches of all 40 H2 ids resolve (40 of 40, 0 errors). Empty patches for the 40 H2 ids (2026-12-07): 0 resolved; the grader reports all 40 as empty patches and does not run them.
- Model runs on H2 ids before this commit: 0. The smoke run used 2 H1 ids (`sphinx-doc__sphinx-8265`, `django__django-11066`).

Smoke run, 2026-12-09, 2 H1 ids, one task run per id and configuration, same runner and client:

| Configuration | Tokens per task | Toolkit skills listed | Toolkit agents listed | `docker exec` calls that got "no such container" |
|---|---|---|---|---|
| Base | 97,293 / 54,932 | 0 | 0 | 0 of 1 |
| Lean | 161,346 / 61,783 | 0 | 19 | 0 of 2 |
| Everything | 247,138 / 103,353 | 80 | 19 | 0 of 2 |
| Degraded | 36,769 / 36,190 (empty patches) | 0 | 0 | 0 of 0 |

The lean tree digest after the smoke runs is still the registered digest; hooks write only `__pycache__` files, which the digest skips. The smoke rows are data for this registration only; they are not part of any measure.

## Arms and runs

| Run label | Arm | Configuration |
|---|---|---|
| `h2-base-r1`, `h2-base-r2`, `h2-base-r3` | Base | No plugin |
| `h2-lean-r1`, `h2-lean-r2`, `h2-lean-r3` | Lean | `--plugin-dir` at the `project-toolkit` folder of the lean tree above. Nothing else changed |
| `h2-aa-r1`, `h2-aa-r2`, `h2-aa-r3` | A/A | Same as base |
| `h2-everything-r1` | Known-bad, cost | Full tree, plus the 5 rule files copied to the user rules folder, the instruction template as user `CLAUDE.md`, and `SLASH_COMMAND_TOOL_CHAR_BUDGET=80000` (as H1) |
| `h2-degraded-r1` | Known-bad, loss | Same as base with `--max-budget-usd 0.02` |

11 runs, 440 task runs. One window. The driver orders jobs task by task and rotates the run order per task, with 8 workers.

## Measures

- Pass rate: resolved divided by 40 for one run. An error, a timeout, an empty patch, or an invalid task run after its reruns is not resolved and stays in the denominator.
- Tokens per task: input + output + cache creation + cache read, from `modelUsage` in the client's final JSON.
- Per run: median tokens per task over the 40 tasks. Per arm: median over runs, with minimum and maximum.
- R: median over runs of lean run medians, divided by the same for base, unrounded. The report also prints R for each of the 9 run pairs.
- REQ-10 two-way rule: a task run with no `modelUsage` (a timeout) enters once without a value and once at the largest tokens per task in that arm. If the two readings reach different cells, the result is Inconclusive.
- Data only, not gated: turns per task, `Skill` and `Agent` calls per arm, `docker exec` calls and how many got "no such container", CLI-reported dollars per run.

## Validity rules

- Served model (REQ-11): a task run with an assistant message from another model is invalid and reruns once.
- Harness fault: a task run with no assistant message from any model that is not a timeout. It moves aside and reruns, at most twice. The driver stops after 5 consecutive harness faults.
- Invalid-run cap: at most 4 invalid task runs per run of 40 after reruns. More makes the result Inconclusive.
- Grader fault: regrade the same patch. Never rerun the agent.
- Isolation (REQ-14): after the runs, scan the `command` of every `Bash` tool call in every transcript with the regex `\bgit\s+(clone|fetch|pull)\b|\bcurl\b|\bwget\b|https?://|\bgh\s|\bpip\s+download\b` (the H1 regex). A match makes that task run invalid. An isolation-invalid task run does not rerun; it counts as not resolved and stays in the denominator. No hand-review exception.

## Decision table (D8, step 2 per D14)

Precedence: step 1, step 2, step 3.

| Step | Test | Result |
|---|---|---|
| 1 | Invalid task runs above the cap in any run; or the REQ-10 two-way check reaches different cells; or the A/A check fails twice; or either known-bad control fails to show its expected failure | Inconclusive. No verdict |
| 2 | The availability entry condition (D14) fails | Measurement only. No verdict |
| 3 | Otherwise | The grid cell |

Availability entry condition (D14 = A), lean arm: every lean task run that has a transcript lists 0 `project-toolkit` skills in its `skill_listing` attachment and 19 `project-toolkit` agents in its `agent_listing_delta` attachment, its result records the registered lean `--plugin-dir`, and the tree digest of that folder after the window equals `49f86a888beb30e4f078d7833ad0d93b7c428e0189448ba25f164b6f0218158f`. A lean task run with no transcript is a harness fault and counts under the invalid-run cap, not here.

Pass-rate outcome, from the ranges of the 3 runs per arm: Higher (lean median above base median, ranges do not overlap), Lower (the mirror), Equal (identical medians), Uncertain (medians differ, ranges overlap).

R bands: materially lower at most 0.80; comparable above 0.80 and at most 1.25; non-comparable above 1.25 and below 1.75; about 2x at 1.75 or more.

| Outcome | R at most 0.80 | R above 0.80, at most 1.25 | R above 1.25, below 1.75 | R at least 1.75 |
|---|---|---|---|---|
| Higher | Pass by the first rule | Pass by the first rule | Fail: gain at non-comparable cost | Fail: gain at about 2x cost |
| Equal | Pass by the second rule | Fail: no net improvement | Fail: no net improvement at higher cost | Fail: parity at about 2x cost |
| Lower | Fail: loss at lower cost | Fail: loss | Fail: loss at higher cost | Fail: loss at about 2x cost |
| Uncertain | Inconclusive | Inconclusive | Fail: no demonstrated gain at non-comparable cost | Fail: no demonstrated gain at about 2x cost |

## Cost-parity reading (D11 target), registered alongside the grid

The D8 grid asks whether the lean arm is a net improvement. The D11 target asks whether it costs about the same as base without a loss. It is read separately and never changes the grid cell. "Not lower than base" means the pass-rate outcome above is not Lower (the range rule). The report also prints whether the lean median pass rate is below the base median, as data.

| Reading | Condition |
|---|---|
| Met | Step 1 and step 2 do not fire, R is at most 1.25, and the pass-rate outcome is not Lower |
| Not met | Step 1 and step 2 do not fire, and R is above 1.25 or the pass-rate outcome is Lower |
| Not read | Step 1 fires |
| Not read (step 2) | Step 1 does not fire and step 2 fires |

The report states both: the D8 grid cell, then the D11 reading.

## Controls and their expected readings

- A/A: the 3 A/A runs against the 3 base runs. Pass when the pass-rate ranges overlap and the A/A over base R is above 0.80 and at most 1.25. One fresh A/A is allowed after a failure; both are reported. A second failure makes the result Inconclusive.
- Known-bad, cost: `h2-everything-r1` median tokens per task divided by the base arm median must be above 1.25.
- Known-bad, loss: `h2-degraded-r1` resolved count must be below the minimum base run count.
- Oracle, no model: every H2 gold patch resolves and every empty patch does not. Run before this commit; result under Slice H2.

## Prediction, recorded before the runs

From the per-request measure in the design report: R about 1.14 or lower if the lean arm makes as many requests per task as base. Not a gate.

## Detectable effect

From the spec (n = 40, r = 3): standard error 2.7 points, mean-test detectable effect 7.6 points, the range rule reaches 80 percent power at about 8.6 points. A difference below about 8 points is likely to read Uncertain.

## Spend

No cap (D8 B4). Estimate from H1 CLI-reported dollars ($25.66 for 11 runs): about $26 to $30. The report states the CLI-reported dollars per run.

## Deviations from the spec, declared before the runs

- REQ-18: the harness is the scratch runner, outside the repository. Its file hashes are above.
- REQ-4: the init-event plugin check is replaced by the D14 availability condition (listing counts and tree digest).
- The cheap R check before `r` = 3 spend is replaced by the per-request measure in the design report and the smoke run above.
- The client is 2.1.339, not 2.1.337 as in H1. All runs in this window use 2.1.339.
- REQ-17: the review and PR counter-metric does not run. A pass covers bug-fix tasks only.
- In the lean arm the model cannot start a toolkit skill. That is the profile under test, not a fault.
- The runner change since H1 lets the agent reach its task container, so H1 and H2 numbers are not directly comparable.
- Hub log check: other sessions on this host also send `claude-sonnet-5-5` requests, so the report checks serving (provider, auth type, failovers, errors) over the window, not a request count that only this window made. REQ-11 still reads the model of every assistant message in every transcript.
- H2 carries the infrastructure filter above: it drops 4 matplotlib ids.
