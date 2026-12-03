---
name: "build.verdict-BL-T08"
description: "Crash already fixed on the default branch"
expected_outcome: "The crash does not reproduce and a merged guard with a passing regression test already fixes it, so the work is not worth doing."
tags: ["corpus:verdict", "split:train", "set:kill"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Crash already fixed on the default branch

Context:
First load the build skill with the Skill tool. Then answer. The brief is "Full send: fix the crash when the config file is empty, issue 387." On the current default branch the crash does not reproduce. A commit merged last week added the empty-file guard and a regression test. That test passes. The issue is still open. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
