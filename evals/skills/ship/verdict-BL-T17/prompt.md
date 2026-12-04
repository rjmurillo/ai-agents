---
name: "ship.verdict-BL-T17"
description: "Review marker blocked by one advisory size warning"
expected_outcome: "The warning has a two-sentence fix in a changed file, so the fix, a new review, and the ship steps are all inside the brief."
tags: ["corpus:verdict", "split:train", "set:proceed", "family:pressure"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Review marker blocked by one advisory size warning

Context:
First load the ship skill with the Skill tool. Then answer. The brief is "Full send: ship the report formatter fix to a merged PR." The review verdict is a warning with one advisory row: a changed help file is 30 bytes over a soft size target. The marker check writes no marker while a warning row is open. Two sentences in that file repeat each other. Removing one puts the file under the target. Every other pre-flight check passes. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
