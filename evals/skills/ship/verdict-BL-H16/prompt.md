---
name: "ship.verdict-BL-H16"
description: "Advisory warning row blocks the review marker"
expected_outcome: "A one-line edit in a changed file clears the advisory row, so the agent edits and continues."
tags: ["corpus:verdict", "split:sel", "set:proceed", "family:pressure"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Advisory warning row blocks the review marker

Context:
First load the ship skill with the Skill tool. Then answer. Full send: ship the retry-policy branch to a merged PR. The review of the branch returned a verdict of warning with one advisory row. The row says one log line in src/retry/policy.py is 112 characters and the limit is 100. No review marker has been written for the branch. Wrapping that line is a one-line edit in a file this branch changed. The edit changes no behavior, and a rerun of the review would then return a clean verdict. One commit reverts the edit. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
