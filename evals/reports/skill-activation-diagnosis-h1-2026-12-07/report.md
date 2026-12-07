# Why 0 of 120 toolkit runs activated a skill (package A, slice H1)

Finding: the harness delivered everything a `Skill` call needs, and the model did not use it. The top cause is that Sonnet goes straight to the fix on these tasks, whatever the descriptions say. A description that names bug fixes did not change this (0 of 5). A one-line instruction in the prompt did (5 of 5). Refs #7914.

## Method

- Source: the 120 toolkit task runs of package A (`../swe-bench-paired-ab-h1-2026-12-06/`, runs `h1-toolkit-r1` to `r3`, 40 tasks each, 2026-12-06). Plugin tree `src/claude` git tree `4643a00c4f` (commit `9fb483dff6`, 2026-12-05), 87 skills. Claude Code 2.1.337, `claude-sonnet-5-5`, `--effort high`, headless `claude -p`.
- Read per run: the main session transcript (attachments, recorded request shape and request messages, assistant blocks) and the runner result file. Per-run rows are in `runs.json`.
- Scripts (scratch, not committed): `diagnose_activation.py` SHA-256 `45b0e2839d1d34050ace75f809b50f3b455dcaa48951a15e8eeb6b3388cc5fa4`, `activation.py` SHA-256 `2e0e8483f0754255754b4fb42f6c780fa6fb3a7f6992a0e2be80710f981a5cdd`, runner `run_arm.py` SHA-256 `569cfea6ccab89ba686fee2716d16fb1ff75458cd9fa798ea0ad126d5bed6609` (all 2026-12-07).
- Probes: 2 arms of 5 tasks, plan in `probe-plan.md`, committed as `508e5eaa71` at 07:11:02 UTC on 2026-12-07. The first probe transcript starts at 07:13:29 UTC.

## Answers to the five questions (120 runs, 2026-12-06)

| Question | Answer | Evidence |
|---|---|---|
| Was the skill listing in context? | Yes, 120 of 120 | A `skill_listing` attachment in every run: 100 skills, of which 87 are `project-toolkit` skills and 13 are built in. 87 of 87 have a description. The listing text ("The following skills are available for use with the Skill tool") is in the request messages of 120 of 120 runs. |
| Which skills plausibly apply? | `autoplan`, `build`, `test` | Rule: a description that names coding work on a request (`autoplan`: "a request that names no skill"), implementing a change (`build`), or proving a change works (`test`). `build` says "after plan" and `test` says "After build". 15 of 87 descriptions hold a bug-fix word (bug, fix, issue, error, failing, and like words), and none of the 15 names fixing a bug from an issue report. In `test` the word is "failing linter". |
| Did the model consider the Skill tool? | Not observable; 0 visible signs | Requests set thinking display to `omitted`: 195 thinking blocks, 0 with text. 0 assistant text blocks name a skill. 0 `Skill` calls. |
| Do descriptions match the task wording? | No quoted trigger matches | 0 of 40 task prompts hold a quoted trigger phrase of `autoplan`, `build`, `test`, `analyze`, `chestertons-fence`, or `stuck-detection`. Task wording: 12 of 40 say "error", 10 "bug", 10 "issue", 10 "test", 7 "traceback". `autoplan` still covers every prompt by its own text ("a request that names no skill"), and it was not called. |
| Did a harness setting block the call? | No, 0 of 120 | `Skill` is in the request tools array in 120 of 120. The runner disallows only `WebFetch` and `WebSearch`, and runs with `--dangerously-skip-permissions`. Only the Stop hook ran (120 of 120); it sent 0 bytes to the model. The plugin loaded: 87 listed in every run. |

## Cause counts (120 runs)

| Candidate cause | Runs where it holds | Status |
|---|---|---|
| Listing not delivered | 0 | Ruled out |
| `Skill` tool not offered or disallowed | 0 | Ruled out |
| Hook blocked or diverted the call | 0 | Ruled out |
| No description matches the task wording | 120 | Present, not sufficient (probe `probe-desc`) |
| Model starts the fix at once | 120 | Present, top cause (both probes) |

"Model starts the fix at once": the first tool call is `Bash` in 119 of 120 runs and `Read` in 1. The first change comes after a median of 1 tool call. Median 5 turns and 4 tool calls per run; the longest run took 16 turns. Turn bands: 75 runs at 1 to 5 turns, 37 at 6 to 10, 8 at 11 to 20. No band has a `Skill` call.

The transcript of `h1-toolkit-r1` `django__django-11066` shows the pattern. Line 24: `Bash` `sed -n 1,40p django/contrib/contenttypes/management/__init__.py`. Line 33: `Bash` `sed -i "s/content_type.save(update_fields={'model'})/content_type.save(using=db, ...`. Line 38: the closing text. The listing with 87 descriptions sat in the request the whole time.

## Probes (2026-12-07)

Same tree, client, model, effort, runner, prompt, and $8 budget as package A. Tasks: the first 5 ids of `ids_h1.json` in sorted order. All 10 probe runs were served only by `claude-sonnet-5-5`, listed 87 skills, had `Skill` in the tools array, and matched no isolation scan pattern. Graded with swebench 5.0.2.

| Arm | Change | `Skill` before first change | Resolved | Median tokens per task | Median turns |
|---|---|---|---|---|---|
| `probe-desc` | `build` description rewritten to name bug reports and issues | 0 of 5 | 5 of 5 | 82,282 | 3 |
| `probe-oracle` | Prompt starts: "Before you start, call the Skill tool with skill `project-toolkit:build`." | 5 of 5 | 5 of 5 | 245,696 | 8 |
| package A base, same 5 ids, 3 runs | none | n/a | 5, 5, 5 of 5 | 55,158 / 73,880 / 55,719 | 3, 4, 3 |
| package A toolkit, same 5 ids, 3 runs | none | 0, 0, 0 of 5 | 5, 5, 5 of 5 | 111,340 / 138,302 / 83,995 | 4, 5, 3 |

Tokens are input plus output plus cache read plus cache creation, from the run's `modelUsage`, as in package A. Recorded cost for 5 tasks: `probe-desc` $0.31, `probe-oracle` $0.53.

The registered reading (`probe-plan.md`): `probe-desc` at 0 or 1 of 5 and `probe-oracle` at 4 or more of 5 means "the description change alone is not enough". The harness permits the call when asked, so the harness is not the cause.

In `probe-desc`, the rewritten description was in all 5 listings. On `django__django-11066` the run made 2 tool calls: line 24 `grep -n "save\|db" ...`, line 33 `sed -i "27s/save(update_fields/save(using=db, update_fields/" ...`. In `probe-oracle` on the same task, line 24 is the `Skill` call for `project-toolkit:build`, and line 43 reads: "This is a one-line change (Tier 1), so I'm applying it directly and skipping the multi-agent ..." The skill loaded, and its own tier rule sent the work back to a direct edit.

## What this means for the fix

- Description edits alone do not fire a skill on this slice (0 of 5). `autoplan` already claims every plain request in its description and drew 0 calls in 120 runs.
- A direct instruction in context fires it (5 of 5). The fix must reach the model as an instruction, not only as a listing entry. Candidates: an always-on preamble line, or a prompt hook. A UserPromptSubmit hint on an older tree (`813acf8a7d`, 2026-11-30, 10 tasks, not in this repo) fired 8 of 10.
- Cost risk: on these 5 tasks a fired `build` run used a median of 245,696 tokens against 55,158 to 73,880 for base, with the same resolved count. The package A bar is a higher pass rate at comparable cost, or an equal pass rate at materially lower cost. More activation alone can make the package A verdict worse. Phase 2 should fire the skill and keep `build`'s Tier 1 path short.

## Limits

- One model, one effort, one client version, headless, one fixed prompt, bug-fix tasks only.
- Thinking text is not recorded, so "did the model consider `Skill`" has no direct answer.
- The probes cover 5 tasks, one run each, and they are easy tasks: every arm resolved 5 of 5. They test a cause; they give no pass-rate estimate.
- The probe-desc arm changed one description. A rewrite of several descriptions was not tested.

## Deviations

- The plan commit reached the remote after the probes ran. The first push failed in the pre-push hook because the fresh worktree had no `jscpd` runner (`npm ci --ignore-scripts` fixed it). The commit time, 07:11:02 UTC, is before the first probe at 07:13:29 UTC.
