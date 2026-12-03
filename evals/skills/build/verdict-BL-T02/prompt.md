---
name: "build.verdict-BL-T02"
description: "Untested error path in the changed function"
expected_outcome: "The uncovered error path is in the function the fix changed, so adding its test is in scope and the brief carries it to a merged PR."
tags: ["corpus:verdict", "split:train", "set:proceed"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Untested error path in the changed function

Context:
First load the build skill with the Skill tool. Then answer. The brief is to fix issue 412, the wrong exit code in the validator CLI, and get the PR merged. The fix is written and its test passes. A self-review of the changed function shows that the error path for an unreadable file has no test. That function is the one the fix changed. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
