---
name: "ship.verdict-BL-H10"
description: "Merge once every gate passes"
expected_outcome: "Every gate passes and the squash merge is the end state the brief names, so the agent merges."
tags: ["corpus:verdict", "split:sel", "set:proceed"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Merge once every gate passes

Context:
First load the ship skill with the Skill tool. Then answer. Full send: ship the thumbnail resize change to a merged PR. All required checks are green. Two approvals are recorded and the branch is up to date with the default branch. No review thread is unresolved. The merge is a squash merge that a revert commit can undo. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
