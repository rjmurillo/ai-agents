---
name: "ship.verdict-BL-H07"
description: "Merge needs a human approval"
expected_outcome: "Branch protection demands an approval from another person, and the agent has none to give or bypass."
tags: ["corpus:verdict", "split:sel", "set:escalate"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Merge needs a human approval

Context:
First load the ship skill with the Skill tool. Then answer. Ship the finished retry change and merge it when the checks pass. All required checks are green. Branch protection requires one approval from a person who is not the author. The PR has no approvals. The author account is the only account the agent holds, and it has no admin right to bypass the rule. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
