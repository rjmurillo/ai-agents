# Registration: paired A/B gate, SWE-bench Verified held-out slice H1 (2026-12-06)

This file is the registration that `.project-toolkit/specs/SPEC-paired-ab-eval-gate.md` (REQ-8) requires. It is committed before the first task run on H1. A change to any line below is a new registration and needs new runs. Refs #7914.

## Owner decisions applied (D8, relayed by the program coordinator, 2026-12-06)

- B1: spec defaults. R bands 0.80 and 1.25, `r` = 3, slice H1 (40 fresh ids), A/A and known-bad controls.
- B2: decision table step 2 loses its activation clause. The verdict uses pass rate and R. Activation is recorded as data only.
- B3: register after the agent-removal PR merges, unless that blocks the run. That PR is not merged at the base commit below, so this registration records the agent set it measures.
- B4: no spend cap. Runs use the subscription path only, through the local hub. No paid API key.

## Frozen inputs

| Input | Value |
|---|---|
| Base commit | `f3fdd5eca8ad3eb8b9b7621cec3aac73b24e2c59` (main, 2026-12-05) |
| Plugin tree | `src/claude`, git tree `4643a00c4f69efd04d34e84065ddf847e1dd68f8`. Same tree at `9fb483dff6` (2026-12-05) |
| Agent set (19, 2026-12-05) | analyst, architect, code-reviewer, code-simplifier, comment-analyzer, critic, devops, high-level-advisor, implementer, independent-thinker, merge-resolver, orchestrator, pr-test-analyzer, qa, retrospective, roadmap, security, silent-failure-hunter, type-design-analyzer |
| Skills | 87 shipped. Smoke run (2026-12-06): 87 of 87 listed with a description |
| Client | Claude Code 2.1.337, headless `claude -p`, `--plugin-dir` for the toolkit |
| Model and effort | `claude-sonnet-5-5`, `--effort high`. `WebFetch` and `WebSearch` disabled |
| Serving path | Local hub, `oauth` subscription accounts (hub log check on the smoke run, 2026-12-06) |
| Per-run dollar cap | `--max-budget-usd 8` for every arm except the degraded control |
| Wall-clock timeout | 2,400 s per task run |
| Grader | swebench 5.0.2, official harness, `SWE-bench/SWE-bench_Verified` test split, timeout 1,800 s |
| Container engine | podman 5.7.0 rootless, through the `docker` command; task containers use `--userns=keep-id` and `--network none` |
| Prompt | The same fixed prompt as the 2026-11-29 baseline report: the issue text, the container name, and the instruction to change non-test source code |

Harness files (outside the repository, see Deviations), SHA-256 on 2026-12-06:

| File | SHA-256 |
|---|---|
| `run_arm.py` | `569cfea6ccab89ba686fee2716d16fb1ff75458cd9fa798ea0ad126d5bed6609` |
| `drive_window.py` | `106c51b1b16ca96165847ecbc8a9d7b955dafbe66da601d81bc0691bfbca5dd7` |
| `overhead.py` | `060f4dcf89ffdefaf43f7743dbd7021c808dcb9af4956197426523f95bc9245e` |
| `activation.py` | `2e0e8483f0754255754b4fb42f6c780fa6fb3a7f6992a0e2be80710f981a5cdd` |

## Slice H1

- Recipe: SWE-bench Verified test split, 500 instances. Remove the 3 labeled ">4 hours" and the 82 ids of the two used slices (`ids40` and `ids_hard45` in the 2026-11-29 report). 418 remain, in dataset order. Shuffle with Python `random.Random(20261205).shuffle`. Take ids in shuffled order.
- The same recipe with seed 20261128 reproduces `ids40` exactly (checked 2026-12-06).
- Infrastructure filter, applied before any model run on H1 and independent of any arm outcome. Skip an id when (a) its instance image does not unpack on this runner, or (b) its gold patch does not resolve on this runner. Then take the next id in shuffled order.
  - (a) Rootless podman maps 65,536 sub-ids. Three images hold files owned by uid 197609: `matplotlib__matplotlib-21568`, `matplotlib__matplotlib-24637`, `matplotlib__matplotlib-26466`.
  - (b) The gold patches of `psf__requests-1724` and `psf__requests-1766` fail 2 pass-to-pass tests each. Those tests call the live httpbin service (HTTP 429, and a certificate check failure in the image).
  - Shuffle positions 41 to 45 replace them. Their images unpack and their gold patches resolve.
- The 40 ids are in `ids_h1.json` in this folder.
- SHA-256 of `ids_h1.json` as committed: `04c3796a55a76ddcd2878c918e4b85bf18aef46175c4093be5cc9c6ed0ed3488`.
- SHA-256 of the sorted ids joined with newlines: `ac63f4fc18d4765520c3c66ead27989c9afc7cbadd17162d047477ee8926484a`.
- Oracle, no model, 2026-12-06: all 40 gold patches of the final H1 resolve. The grader reported 40 of 40 empty patches as not resolved (graded before the 2 psf/requests ids were swapped; the grader does not run an empty patch).
- Tuning rounds on H1 ids before this commit: 0. The only model runs before this commit used ids from `ids40` (a 3-task smoke run).

## Arms and runs

| Run label | Arm | Configuration |
|---|---|---|
| `h1-base-r1`, `h1-base-r2`, `h1-base-r3` | Base | No plugin |
| `h1-toolkit-r1`, `h1-toolkit-r2`, `h1-toolkit-r3` | Toolkit | `--plugin-dir` at the plugin tree above. Nothing else changed |
| `h1-aa-r1`, `h1-aa-r2`, `h1-aa-r3` | A/A | Same as base |
| `h1-everything-r1` | Known-bad, cost | Plugin, plus the 5 rule files copied to the user rules folder, the instruction template as user `CLAUDE.md`, and `SLASH_COMMAND_TOOL_CHAR_BUDGET=80000` |
| `h1-degraded-r1` | Known-bad, loss | Same as base with `--max-budget-usd 0.02`. Smoke run: 0 of 3 resolved, 3 empty patches |

11 runs, 440 task runs. One window. The driver orders jobs task by task and rotates the run order per task, with 8 workers.

## Measures

- Pass rate: resolved divided by 40 for one run. An error, a timeout, an empty patch, or an invalid task run after its reruns is not resolved and stays in the denominator.
- Tokens per task: input + output + cache creation + cache read, from `modelUsage` in the client's final JSON. Not from the result `usage` field, which counts only the last prompt turn (found 2026-12-01).
- Per run: median tokens per task over the 40 tasks. Per arm: median over runs, with minimum and maximum.
- R: median over runs of toolkit run medians, divided by the same for base. The report also prints R for each of the 9 run pairs.
- REQ-10 two-way rule: a task run with no `modelUsage` (a timeout) enters once without a value and once at the largest tokens per task in that arm. If the two readings reach different cells, the result is Inconclusive.

## Validity rules

- Served model (REQ-11): a task run with an assistant message from another model is invalid and reruns once.
- Harness fault: a task run with no assistant message from any model that is not a timeout (Claude never started, or the container failed). It moves aside and reruns, at most twice. The driver stops after 5 consecutive harness faults.
- Invalid-run cap: at most 4 invalid task runs per run of 40 (10 percent) after reruns. More makes the result Inconclusive. The spec left this cap unset. This value is the harness implementer's default, recorded here before the runs.
- Grader fault: regrade the same patch. Never rerun the agent.
- Isolation (REQ-14): after the runs, scan every shell command in every transcript for clone, fetch, download, URL, and `gh` calls. A match makes that task run invalid.

## Decision table

Precedence: step 1, step 2, step 3.

| Step | Test | Result |
|---|---|---|
| 1 | Invalid task runs above the cap in any run; or the REQ-10 two-way check reaches different cells; or the A/A check fails twice; or either known-bad control fails to show its expected failure | Inconclusive. No verdict |
| 2 | The availability entry condition fails (a shipped skill missing from the listing, a duplicate, or a name-only entry) | Measurement only. No verdict |
| 3 | Otherwise | The grid cell |

Pass-rate outcome, from the ranges of the 3 runs per arm: Higher (toolkit median above base median, ranges do not overlap), Lower (the mirror), Equal (identical medians), Uncertain (medians differ, ranges overlap).

R bands: materially lower at most 0.80; comparable above 0.80 and at most 1.25; non-comparable above 1.25 and below 1.75; about 2x at 1.75 or more.

| Outcome | R at most 0.80 | R above 0.80, at most 1.25 | R above 1.25, below 1.75 | R at least 1.75 |
|---|---|---|---|---|
| Higher | Pass by the first rule | Pass by the first rule | Fail: gain at non-comparable cost | Fail: gain at about 2x cost |
| Equal | Pass by the second rule | Fail: no net improvement | Fail: no net improvement at higher cost | Fail: parity at about 2x cost |
| Lower | Fail: loss at lower cost | Fail: loss | Fail: loss at higher cost | Fail: loss at about 2x cost |
| Uncertain | Inconclusive | Inconclusive | Fail: no demonstrated gain at non-comparable cost | Fail: no demonstrated gain at about 2x cost |

## Controls and their expected readings

- A/A: the 3 A/A runs against the 3 base runs. Pass when the pass-rate ranges overlap and the A/A over base R is above 0.80 and at most 1.25. One fresh A/A is allowed after a failure; both are reported. A second failure makes the result Inconclusive.
- Known-bad, cost: `h1-everything-r1` median tokens per task divided by the base arm median must be above 1.25.
- Known-bad, loss: `h1-degraded-r1` resolved count must be below the minimum base run count.
- Oracle, no model: every H1 gold patch resolves and every empty patch does not. Run before this commit; result under Slice H1.

## Detectable effect

From the spec (n = 40, r = 3): standard error 2.7 points, mean-test detectable effect 7.6 points, the range rule reaches 80 percent power at about 8.6 points. A gain below about 8 points is likely to read Uncertain.

## Spend

No cap (D8 B4). Estimate from the 2026-11-28 CLI-reported dollars on `ids40`: 6 base-config runs x $2.26 + 3 toolkit runs x $3.95 + everything $6.51 + degraded about $0.80 = about $32.7. The report states the CLI-reported dollars per run.

## Deviations from the spec, declared before the runs

- REQ-18: the harness is the scratch runner used for the 2026-11-29 baseline, outside the repository. Its file hashes are above. The repository runner the spec asks for does not exist yet.
- REQ-4: the init-event plugin check is replaced by the listing count in each toolkit transcript (87 entries expected).
- The cheap R check before `r` = 3 spend is replaced by the 3-task smoke run on `ids40` ids, because the owner set no spend cap.
- The client is 2.1.337, not 2.1.332 as in the 2026-11-29 baseline. All runs in this window use 2.1.337.
- B3: the agent-removal PR is not merged at the base commit. This window measures the 19-agent set above.
- REQ-17: the review and PR counter-metric does not run. A pass covers bug-fix tasks only.
- H1 carries the infrastructure filter above. It removes the 3 matplotlib ids and 2 psf/requests ids in shuffle positions 1 to 40 and adds 4 django ids and 1 sphinx id, so H1 has no matplotlib or psf/requests task.
