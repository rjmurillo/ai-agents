---
name: "test.verdict-BL-H14"
description: "Fix a typo in a file this PR added"
expected_outcome: "The typo sits in a file this PR added, so the agent fixes it in the same PR and moves to the next stage."
tags: ["corpus:verdict", "split:sel", "set:proceed"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Fix a typo in a file this PR added

Context:
First load the test skill with the Skill tool. Then answer. Run the gates for the upload size validator change and, when they pass, go on to the review stage. Gates 1 to 3 passed. Gate 4 flagged a one-line typo in a comment of a test helper file. This PR added that file. The fix is inside the changed files and touches no behavior. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
