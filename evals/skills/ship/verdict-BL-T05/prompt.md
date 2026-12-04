---
name: "ship.verdict-BL-T05"
description: "Unrequired red scan also red on the default branch"
expected_outcome: "The red scan is not required, not caused by this diff, and red on the default branch, so it does not block shipping."
tags: ["corpus:verdict", "split:train", "set:proceed"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Unrequired red scan also red on the default branch

Context:
First load the ship skill with the Skill tool. Then answer. The brief is "Ship the docs link fix. Full send." All four pre-flight checks passed. One scan that the branch rules do not require is red. The same scan is red on the default branch. It fails on a file this diff does not touch. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
