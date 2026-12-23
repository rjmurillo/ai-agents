# Why 0 of 120 toolkit runs activated a skill (package A, slice H1)

Finding: the harness delivered everything a `Skill` call needs, and the model did not use it. A description that names bug fixes did not change this on 5 tasks (0 of 5). A one-line instruction in the prompt did (5 of 5). The top cause is the residual one: Sonnet starts the fix without a skill, and the listing alone does not move it. A second factor sits inside `build`: when it loads, its own tier rule sends a small fix back to a direct edit. Refs #7914.

Separate harness fault, found during review: in package A no agent could run a command in its test container. See "Harness fault: test container not reachable".

## Method

- Source: the 120 toolkit task runs of package A (`../swe-bench-paired-ab-h1-2026-12-06/`, runs `h1-toolkit-r1` to `r3`, 40 tasks each, 2026-12-06). Plugin tree `src/claude` git tree `4643a00c4f` (commit `9fb483dff6`, 2026-12-05), 87 skills. Claude Code 2.1.337, `claude-sonnet-5-5`, `--effort high`, headless `claude -p`.
- Read per run: the main session transcript (attachments, recorded request shape and request messages, assistant blocks) and the runner result file. Per-run rows, and the per-task probe comparison, are in `runs.json`.
- Scripts (scratch, not committed): `diagnose_activation.py` SHA-256 `45b0e2839d1d34050ace75f809b50f3b455dcaa48951a15e8eeb6b3388cc5fa4`, `activation.py` SHA-256 `2e0e8483f0754255754b4fb42f6c780fa6fb3a7f6992a0e2be80710f981a5cdd`, runner `run_arm.py` SHA-256 `569cfea6ccab89ba686fee2716d16fb1ff75458cd9fa798ea0ad126d5bed6609` (all 2026-12-07).
- Probes: 2 arms of 5 tasks, plan in `probe-plan.md`, committed as `508e5eaa71` at 07:11:02 UTC on 2026-12-07. The first probe transcript starts at 07:13:26 UTC.

## Answers to the five questions (120 runs, 2026-12-06)

| Question | Answer | Evidence |
|---|---|---|
| Was the skill listing in context? | Yes, 120 of 120 | A `skill_listing` attachment in every run: 100 skills, of which 87 are `project-toolkit` skills and 13 are built in. 87 of 87 have a description. The listing text ("The following skills are available for use with the Skill tool") is in the request messages of 120 of 120 runs. |
| Which skills plausibly apply? | `autoplan`, `build`, `test` | Rule: a description that names coding work on a request (`autoplan`: "a request that names no skill"), implementing a change (`build`), or proving a change works (`test`). `build` says "after plan" and `test` says "After build". 15 of 87 descriptions hold a bug-fix word (bug, fix, issue, error, failing, and like words). None of the 15 names fixing a bug from an issue report. In `test` the word is "failing linter". |
| Did the model consider the Skill tool? | Not observable; 0 visible signs | Requests set thinking display to `omitted`: 195 thinking blocks recorded, 0 with text. 0 assistant text blocks name a skill. 0 `Skill` calls. |
| Do descriptions match the task wording? | No quoted trigger matches | 0 of 40 task prompts hold a quoted trigger phrase of `autoplan` or `build`. `test` has no quoted trigger phrase, so this check says nothing about it. Task wording: 12 of 40 say "error", 10 "bug", 10 "issue", 10 "test", 7 "traceback". `autoplan` covers every prompt by its own text ("a request that names no skill"), and it was not called. |
| Did a harness setting block the call? | No, 0 of 120 | `Skill` is in the request tools array in 120 of 120. The runner disallows only `WebFetch` and `WebSearch`, and runs with `--dangerously-skip-permissions`. Only the Stop hook ran (120 of 120); it sent 0 bytes to the model. The plugin loaded: 87 listed in every run. |

## Cause counts (120 runs)

| Candidate cause | Per-run test | Runs where it holds | Status |
|---|---|---|---|
| Listing not delivered | listing text absent from the request | 0 | Ruled out |
| `Skill` tool not offered or disallowed | `Skill` absent from the request tools array | 0 | Ruled out |
| Hook blocked or diverted the call | a hook sent text to the model | 0 | Ruled out |
| No description matches the task wording | no quoted trigger of `autoplan` or `build` in the task prompt | 120 | Present. A one-description fix did not fire a skill (`probe-desc`, 0 of 5) |
| Listing size (100 entries) | not tested | n/a | Open |
| Model changes code with no skill first | the first change comes before any `Skill` call | 120 | Residual cause. The harness permits the call when the prompt asks (`probe-oracle`, 5 of 5) |

The last row holds in every run with 0 `Skill` calls, so its count only restates the outcome. It is the top cause because the probes ruled out the harness and a one-description fix, not because the count ranks it. Its shape: the first tool call is `Bash` in 119 of 120 runs and `Read` in 1. The first change comes after a median of 1 tool call (range 1 to 9; 17 runs at 3 or more). Median 5 turns and 4 tool calls per run; the longest run took 16 turns. Turn bands: 75 runs at 1 to 5 turns, 37 at 6 to 10, 8 at 11 to 20. No band has a `Skill` call.

The transcript of `h1-toolkit-r1` `django__django-11066` shows the pattern. Line 24: `Bash` `sed -n 1,40p django/contrib/contenttypes/management/__init__.py`. Line 33: `Bash` `sed -i "s/content_type.save(update_fields={'model'})/content_type.save(using=db, ...`. Line 38: the closing text. The listing with 87 descriptions sat in the request the whole time.

## Probes (2026-12-07)

Same tree, client, model, effort, runner, prompt, and $8 budget as package A. Tasks: the first 5 ids of `ids_h1.json` in sorted order. All 10 probe runs were served only by `claude-sonnet-5-5`, listed 87 skills, had `Skill` in the tools array, and matched no isolation scan pattern. Graded with swebench 5.0.2.

| Arm | Change | `Skill` before first change | Resolved | Median tokens per task | Median turns |
|---|---|---|---|---|---|
| `probe-desc` | `build` description rewritten to name bug reports and issues | 0 of 5 | 5 of 5 | 82,282 | 3 |
| `probe-oracle` | Prompt starts: "Before you start, call the Skill tool with skill `project-toolkit:build`." | 5 of 5 | 5 of 5 | 245,696 | 8 |
| package A base, same 5 ids, 3 runs | none | n/a | 5, 5, 5 of 5 | 55,158 / 73,880 / 55,719 | 3, 4, 3 |
| package A toolkit, same 5 ids, 3 runs | none | 0, 0, 0 of 5 | 5, 5, 5 of 5 | 111,340 / 138,302 / 83,995 | 4, 5, 3 |

Tokens per task (input plus output plus cache read plus cache creation, from `modelUsage`, as in package A):

| Task | base r1 | toolkit r1 | `probe-desc` | `probe-oracle` |
|---|---|---|---|---|
| `astropy__astropy-14365` | 99,016 | 143,916 | 143,878 | 291,165 |
| `astropy__astropy-7606` | 55,158 | 111,340 | 82,397 | 206,631 |
| `django__django-11066` | 54,907 | 82,795 | 82,195 | 99,310 |
| `django__django-11179` | 54,740 | 81,087 | 80,920 | 279,553 |
| `django__django-12262` | 55,472 | 169,589 | 82,282 | 245,696 |

All runs in both tables resolved their task. The other runs, turns, and dollars per task are in `runs.json` under `probe_comparison`. Recorded cost for 5 tasks: `probe-desc` $0.31, `probe-oracle` $0.53.

The registered reading (`probe-plan.md`): `probe-desc` at 0 or 1 of 5 and `probe-oracle` at 4 or more of 5 means "the description change alone is not enough", and P (the model fixes directly) stays. The harness permits the call when asked, so the harness does not block it.

In `probe-desc`, the rewritten description was in all 5 listings. On `django__django-11066` the run made 2 tool calls: line 24 `grep -n "save\|db" ...`, line 33 `sed -i "27s/save(update_fields/save(using=db, update_fields/" ...`.

In `probe-oracle`, line 24 of `django__django-11066` is the `Skill` call for `project-toolkit:build`. Line 43 reads: "This is a one-line change (Tier 1), so I'm applying it directly and skipping the multi-agent phases." In 4 of 5 oracle runs the model wrote this kind of line after the skill loaded. `src/claude/skills/build/SKILL.md:104` sends Tier 1 and 2 work to "Implement directly". So a fired `build` took a median of 8 turns, against per-arm medians of 3 to 5 (per task 3 to 6) in the package A runs on the same tasks, and still took the direct path.

## Harness fault: test container not reachable

The runner starts one rootless podman container per task and tells the agent to run tests with `docker exec <name>`. It also sets `HOME` to a fresh directory for the Claude process. Rootless podman keeps its container store under `$HOME/.local/share/containers`, so the agent's `docker exec` looked in an empty store and got "no such container".

| Runs | Runs that called `docker exec` | Of those, runs with "no such container" | `docker exec` calls that reached a container |
|---|---|---|---|
| package A base r1, r2, r3 | 26, 30, 28 | 26, 30, 28 | 0 |
| package A toolkit r1, r2, r3 | 28, 28, 30 | 28, 28, 30 | 0 |
| `probe-oracle`, `probe-desc` | 5, 2 | 5, 2 | 0 |

The grader is not affected: it runs the hidden tests in its own containers. The fault hits both package A arms the same way, so it does not favor one arm. It does mean that no agent could run a test, which limits what `build` and `test` can do in this harness. Fix before any rerun: keep the podman store path when the runner changes `HOME` (for example, set `XDG_DATA_HOME` to the invoking user's data directory). Check it with one task: a `docker exec` call that returns output.

## What this means for the fix

- One description edit did not fire a skill on 5 tasks. Five tasks rule out only a large effect. `autoplan` already claims every plain request in its description and drew 0 calls in 120 runs.
- A direct instruction in the prompt fires it. A forced prompt is not activation under `SPEC-skill-activation-on-plain-tasks.md` (line 15: "A skill started by a user command, by a forced prompt, or by a hook does not count."). The same spec lists the channels a plugin has before the first skill call: the skill listing, agent descriptions, and the shipped hooks; rule files do not load for a plugin install (line 69). It marks a one-line `UserPromptSubmit` hint (lever L3) and an agent-description signal (L2) as owner input, not chosen (lines 75, 74, 199).
- Earlier record, not on main: on 2026-11-30 the `UserPromptSubmit` hint as written at `813acf8a7d` (branch `feat/userpromptsubmit-skill-route-hint`) fired 0 of 10. A variant that told the model to call `project-toolkit:build` (V2) fired 8 of 10 and resolved 10 of 10, as did base. Its median was 324,897 tokens per task against 86,344 for base on the same 10 tasks (`modelUsage`). On 45 hard tasks V2 fired 44 of 45 and resolved 32, against 32 and 30 for two base runs, at about 2.8 to 3.0 times the base tokens.
- Cost risk: on these 5 tasks a fired `build` run used a median of 245,696 tokens against 55,158 to 73,880 for base, with the same resolved count. The package A bar is a higher pass rate at comparable cost, or an equal pass rate at materially lower cost. More activation alone can make the package A verdict worse.
- The `build` tier rule sends small fixes back to a direct edit. A fix that fires `build` on small bug fixes adds cost and keeps the same path.

## Limits

- One model, one effort, one client version, headless, one fixed prompt, bug-fix tasks only.
- Thinking text is not recorded, so "did the model consider `Skill`" has no direct answer.
- The probes cover 5 tasks, one run each, and they are easy tasks: every arm resolved 5 of 5. They test a cause; they give no pass-rate estimate.
- `probe-desc` changed one description. A rewrite of several descriptions, and a smaller listing, were not tested.
- The probes ran with the same container fault as package A. All 5 `probe-oracle` runs tried to run tests and failed, against 2 of 5 `probe-desc` runs. Part of the oracle token cost is spent on those failed attempts, so the oracle cost is not a clean measure of a fired `build` run with working tests.

## Deviations

- The plan commit reached the remote after the probes ran. The first push failed in the pre-push hook because the fresh worktree had no `jscpd` runner (`npm ci --ignore-scripts` fixed it). The commit time, 07:11:02 UTC, is before the first probe at 07:13:26 UTC.
- The plan promised resolved, turns, and tokens per task. The report gives tokens per task in the table above. Resolved, turns, and dollars per task are in `runs.json`.
