# Paired A/B gate on SWE-bench Verified slice H1: verdict report (2026-12-06)

Verdict: **Fail: no demonstrated gain at non-comparable cost.** The toolkit arm resolved a median of 34 of 40 tasks and the base arm 35 of 40, with overlapping ranges. The toolkit arm used 1.49 times the base tokens per task. The pass covers bug-fix tasks only (REQ-17); review and PR work is not measured. The verdict uses the registered decision table, which drops the spec's activation clause under owner decision D8 B2. Under the unamended spec, activation of 0 of 120 gives no verdict, only this grid cell as a measurement (see Deviations). Refs #7914.

## Method

- Rules: `registration.md` in this folder, commit `30804fcbcb32493177d63d6c753d6ca3f906375b`, pushed at 07:38:22 UTC on 2026-12-06. The earliest transcript event in any H1 task run is at 07:39:46 UTC, and the first H1 result file at 07:40:15 UTC. File SHA-256 at that commit: `c4f0c964e415b89e7026887ce19eca6e15068f1b91de63c67d4ce25bb4bf2af0`.
- Base commit `f3fdd5eca8` (2026-12-05). Plugin tree `src/claude` git tree `4643a00c4f`. 19 agents, 87 skills.
- Claude Code 2.1.337, `claude-sonnet-5-5`, `--effort high`, headless, one fixed prompt per task. swebench 5.0.2 grader. Rootless podman 5.7.0.
- Slice H1: 40 ids in `ids_h1.json` (SHA-256 `04c3796a55a76ddcd2878c918e4b85bf18aef46175c4093be5cc9c6ed0ed3488`), none from the 82 used ids.
- Window: 11 runs, 440 task runs, interleaved task by task, 8 workers, one window from 07:38 to 08:31 UTC on 2026-12-06. `r` = 3.
- Serving: hub log for `claude-sonnet-5-5` requests from 07:38 to 08:32 UTC on 2026-12-06: 2,366 requests, all `claude`/`oauth` (subscription), 0 failovers, 0 errors.
- Served model (REQ-11): the harness reads the `model` field of every assistant message in every transcript. All 440 task runs show only `claude-sonnet-5-5`: 0 runs from another model, 0 reruns.

## Results per run

Tokens per task are input + output + cache creation + cache read, from `modelUsage` in the client's final JSON (registration, Measures). In all 440 task runs `modelUsage` holds only `claude-sonnet-5-5`. All 440 task runs: status ok, 0 timeouts, 0 grader errors, 0 harness faults, 0 reruns. 12 task runs are invalid under the isolation rule (see Isolation scan). "Resolved of 40" counts only valid task runs; "Graded" is the grader count before that rule.

| Run | Resolved of 40 (graded) | Median tokens per task | Median cache read | Median cache creation | Median output | CLI dollars |
|---|---|---|---|---|---|---|
| `h1-base-r1` | 34 (36) | 96,124 | 85,991 | 8,787 | 1,032 | $1.95 |
| `h1-base-r2` | 36 (37) | 96,142 | 86,652 | 8,980 | 1,000 | $1.90 |
| `h1-base-r3` | 35 (36) | 97,619 | 87,221 | 9,254 | 1,130 | $1.90 |
| `h1-toolkit-r1` | 34 (36) | 144,148 | 124,595 | 18,207 | 1,121 | $3.05 |
| `h1-toolkit-r2` | 35 (36) | 140,571 | 122,091 | 18,043 | 1,034 | $3.04 |
| `h1-toolkit-r3` | 34 (35) | 143,572 | 123,905 | 18,103 | 1,131 | $3.09 |
| `h1-aa-r1` | 35 (36) | 94,040 | 84,619 | 8,798 | 910 | $1.97 |
| `h1-aa-r2` | 34 (35) | 96,926 | 86,747 | 8,728 | 1,123 | $1.88 |
| `h1-aa-r3` | 35 (36) | 87,294 | 77,281 | 8,914 | 964 | $1.87 |
| `h1-everything-r1` | 36 (37) | 210,333 | 183,714 | 25,591 | 1,189 | $4.06 |
| `h1-degraded-r1` | 0 (40 empty patches) | 36,284 | 29,030 | 7,036 | 226 | $0.94 |

Median input tokens per task: 4 to 12 in every run. The table rounds a median that ends in .5 up. Resolved ids, isolation-invalid ids, and per-run counts are in `runs.json`.

ADR-057 classes (REQ-12), per arm of 120 task runs (A/A 120, everything 40, degraded 40): every task run is `genuine`. Each arm has 0 `timeout`, 0 `harness_or_serving`, and 0 `grader_error`. The harness does not detect `refusal`; the spec counts an empty patch as `genuine` unless the model declined, and only the degraded control has empty patches (40, from its dollar cap). The 12 isolation-invalid task runs stay `genuine` by class and count as not resolved.

## Verdict arithmetic

- Pass rate, valid task runs only: base 34, 36, 35 (median 35, range 34 to 36). Toolkit 34, 35, 34 (median 34, range 34 to 35). Medians differ and ranges overlap: Uncertain.
- R: median of toolkit run medians 143,572 divided by median of base run medians 96,142 = 1.4933. Band: above 1.25, below 1.75.
- R over the 9 run pairs: 1.440 to 1.500.
- REQ-10 two-way check: no task run lacks a usage record, so both readings give R = 1.4933 and the same cell.
- Grid cell: Uncertain, R in 1.25 to 1.75: **Fail: no demonstrated gain at non-comparable cost**.
- Discordant tasks (different resolved-run counts between arms, valid task runs only): `scikit-learn__scikit-learn-10908` (base 3 of 3, toolkit 2 of 3), `django__django-15732` (base 1 of 3, toolkit 0 of 3), `sympy__sympy-20590` (base 3 of 3, toolkit 2 of 3), and `sympy__sympy-13615` (base 2 of 3, toolkit 3 of 3). The two sympy entries come from the isolation rule: each arm lost one graded-resolved task run to a `pip download` match.
- Before the isolation rule the grader counts read base 36, 37, 36 and toolkit 36, 36, 35: Equal, and the cell **Fail: no net improvement at higher cost**. Both readings fail the pass bar.

## Controls and entry conditions

| Check | Registered expectation | Result | Reading |
|---|---|---|---|
| A/A | Ranges overlap, A/A over base R in 0.80 to 1.25 | A/A 35, 34, 35 against base 34, 36, 35; R 0.978 | Pass |
| Known-bad, cost | Everything-loaded R above 1.25 | R 2.188, 36 resolved | Pass (reads Fail on cost) |
| Known-bad, loss | Degraded resolved below base minimum (34) | 0 of 40 | Pass (reads Lower) |
| Oracle | Gold resolves, empty does not | 40 of 40 gold on the final ids. Empty patches: not resolved, graded on the set before the 2 psf/requests swaps (38 of the final 40 ids); the grader marks an empty patch not resolved without running its tests | Pass on gold; empty-patch leg covers 38 ids |
| Invalid-run cap | At most 4 per run | At most 2 in any run (isolation rule) | Pass |
| Availability | 87 shipped skills listed with a description | 87 of 87 in all 120 toolkit task runs | Pass |

Decision table step 1: no failure. Step 2: no failure. Step 3 gives the cell above.

## Data only

- Activation (D8 B2): 0 of 120 toolkit task runs made a `Skill` call; 0 `Agent` calls. The everything-loaded run: 0 of 40.
- Listing overhead, measured on `h1-toolkit-r1` against `h1-base-r1`: 9,070 to 9,075 extra prompt tokens on the first request of each task (median 9,073). Tool definitions and the system prompt match the base arm.
- Hooks: the Stop hook ran in every toolkit task run, sent 0 bytes to the model, and added no turn.
- The cost gap sits in prompt context: median cache read rises from about 86,700 to about 123,900 tokens per task and cache creation from about 9,000 to about 18,100. Median output tokens per task are about equal (1,000 to 1,130 in both arms).
- Isolation scan (REQ-14): the pattern matched shell commands in 12 task runs. The registration says: "A match makes that task run invalid." All 12 are invalid and count as not resolved; all 12 were graded resolved. 10 are code edits on `django__django-13820` (every run except the degraded control) whose text holds a `https://docs.python.org` URL from a source comment. 2 run `pip download mpmath` (`h1-base-r1` `sympy__sympy-13615`, `h1-toolkit-r1` `sympy__sympy-20590`). By hand review none fetched a fix, but the registered rule has no hand-review exception, so the verdict applies the rule as written. The scan regex is `\bgit\s+(clone|fetch|pull)\b`, `\bcurl\b`, `\bwget\b`, `https?://`, `\bgh\s`, or `\bpip\s+download\b`, over the `command` of every `Bash` tool call. The registration did not hash the scan and verdict script (`gate_report.py`, SHA-256 `b99ba16469afc304d623a621b26986561a73e6880c1f3b47e06243b1ecf04eae` on 2026-12-06).

## Spend and runs

- Actual task runs: 440, as registered. Reruns: 0 (see Deviations for isolation-invalid task runs).
- CLI-reported dollars: $25.66 in all (registered estimate about $32.7). Base-config runs $11.47, toolkit $9.18, everything $4.06, degraded $0.94. These are CLI list-price figures; the requests used the subscription path.

## Limits

- One model, one effort level, one client version, headless, one prompt per task, bug-fix tasks only.
- `n` = 40, `r` = 3: the range rule reaches 80 percent power at about 8.6 points (spec, Detectable effect). A toolkit gain smaller than that would likely read Uncertain, not Higher. The observed difference is 1 task (2.5 points) at the median, in the base arm's favor.
- Base resolved 34 to 36 of 40 valid task runs (36 to 37 graded), so the slice leaves 4 to 6 failures of headroom for a gain.
- The isolation rule matches a URL in any shell command text, so it also caught code edits that only quote a documentation URL. It removes 1 or 2 resolved task runs from every run except the degraded control, and from both arms alike.
- The slice holds no matplotlib or psf/requests task (registration, Slice H1).

## Deviations from the registered plan

- Isolation reruns: the registration does not say whether an isolation-invalid task run reruns. The scan runs after the window ("after the runs"), so no task run reran; all 12 count as not resolved.
- Scan pattern: the registration names the scan targets (clone, fetch, download, URL, `gh`) but not the regex, and it did not hash the scan and verdict script. Both are recorded under Data only, Isolation scan.
- Activation (D8 B2): the registration drops the activation clause of decision table step 2 as an owner decision, recorded before the runs. `SPEC-paired-ab-eval-gate.md` is not amended in this change. Under the unamended spec, activation of 0 of 120 would fall in step 2: "Measurement only. The report may print R and the grid cell it would fall in. No verdict."

The first version of this report (commit `c88abf7bb7`, 2026-12-06) kept the 12 isolation matches valid after a hand review. That departed from the registered rule. This version applies the rule as committed at `30804fcbcb` and recomputes pass rates, controls, the grid cell, and the verdict from the raw grade reports. Token medians, R, and dollars do not change: the registration computes tokens over all 40 task runs. The registration lists the declared deviations from the spec.

## Addendum 2026-12-07: test container not reachable

Found after the verdict, in the activation diagnosis (`../skill-activation-diagnosis-h1-2026-12-07/report.md`). The verdict, the registration, and every number above do not change.

The runner set `HOME` for the Claude process. Rootless podman keeps its container store under `$HOME`, so the agent's `docker exec` looked in an empty store and every call returned "no such container". No agent in any run could run a command in its task container, where the project environment lives. The grader ran the hidden tests in its own containers and was not affected.

| Run | Task runs that called `docker exec` | Calls | Calls that reached a container |
|---|---|---|---|
| `h1-base-r1`, `r2`, `r3` | 26, 30, 28 | 26, 30, 28 | 0 |
| `h1-toolkit-r1`, `r2`, `r3` | 28, 28, 30 | 28, 28, 30 | 0 |
| `h1-aa-r1`, `r2`, `r3` | 24, 28, 25 | 24, 28, 25 | 0 |
| `h1-everything-r1` | 32 | 32 | 0 |
| `h1-degraded-r1` | 1 | 1 | 0 |

Each task run that tried made one call, got the error (the degraded run's one call has no recorded result), and did not try again. The fault hit both arms alike, so it does not favor one arm. Some agents ran a test command on the host instead, outside the task container: 160 task runs ran a Bash command that names `pytest`, `runtests.py`, `bin/test`, `unittest`, or `tox` without `docker exec`, and 10 of them got output that reports passing tests (base 3, toolkit 4, A/A 1, everything 2). So the H1 result describes agents that, with few exceptions, could not run the project tests. A skill such as `build` or `test`, which depends on running tests, could not do its work in this harness. The runner is scratch, not in this repository. The fix (2026-12-07) sets `CONTAINERS_STORAGE_CONF` for the Claude process to a file that pins the store. On the same 5 tasks after the fix, 11 of 11 `docker exec` calls reached the container (`../skill-description-plain-tasks-2026-12-07/report.md`). The next registration records the fixed runner hash.
