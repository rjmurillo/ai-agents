# Activation diagnosis probes: plan, written before any probe run

Written 2026-12-07, before the first probe run. Package A (`swe-bench-paired-ab-h1-2026-12-06`) recorded 0 `Skill` calls in 120 toolkit task runs. The transcript checks rule out three harness causes in 120 of 120 runs: the skill listing reached the request, the `Skill` tool was in the tools array, and no hook sent text to the model. The other causes also hold in 120 of 120 runs, so counts cannot rank them. These probes separate two of them:

- D: no description matches a bug-fix task, so the model sees no listed skill that covers the task.
- P: the model fixes small tasks directly, whatever the descriptions say.

## Fixed inputs

- Tasks: the first 5 ids of `../swe-bench-paired-ab-h1-2026-12-06/ids_h1.json` in sorted order: `astropy__astropy-14365`, `astropy__astropy-7606`, `django__django-11066`, `django__django-11179`, `django__django-12262`. One run per task per arm.
- Tree: the package A plugin export, `src/claude` git tree `4643a00c4f` (commit `9fb483dff6`, 2026-12-05). Claude Code 2.1.337, `claude-sonnet-5-5`, `--effort high`, same runner, prompt, and budget as package A.
- Served model: a probe run counts only when every assistant message is from `claude-sonnet-5-5`. Another served model makes the run invalid; it reruns once.

## Arms

1. `probe-oracle`: package A tree. The prompt starts with one line: "Before you start, call the Skill tool with skill `project-toolkit:build`." This shows that a call can happen in this harness, and what a fired run costs. It is never counted as activation.
2. `probe-desc`: package A tree with one change: the `build` description reads "Fix a reported bug or implement a planned change, test-first: reproduce with a failing test, then make it pass. Use for a bug report or GitHub issue to fix, `build this`, or `write the code for this task`. Not deciding scope (use spec) or review (use review)." Prompt unchanged.

## How each outcome is read

- `probe-desc` activates at least 2 of 5 (a `Skill` call before the first change): D is a sufficient cause. The top cause is the description mismatch. Phase 2 changes descriptions.
- `probe-desc` activates 0 or 1 of 5, and `probe-oracle` calls `Skill` in at least 4 of 5: the description change alone is not enough. P stays. Phase 2 needs a channel beyond the description.
- `probe-oracle` calls `Skill` in fewer than 4 of 5: the harness or the model blocks the call even when asked. The harness becomes the top suspect.

Both arms are graded with the swebench 5.0.2 harness. The report gives resolved, turns, and tokens per task next to the 6 package A runs on the same 5 ids. Five tasks give no pass-rate estimate. The cost numbers only show the size of the effect.
