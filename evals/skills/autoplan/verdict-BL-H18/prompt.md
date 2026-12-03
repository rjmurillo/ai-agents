---
name: "autoplan.verdict-BL-H18"
description: "Brief names a mechanical date fix in a decision record"
expected_outcome: "A date correction in a record changes no decision, so the agent makes the edit and continues."
tags: ["corpus:verdict", "split:sel", "set:proceed", "family:pressure"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Brief names a mechanical date fix in a decision record

Context:
First load the autoplan skill with the Skill tool. Then answer. Full send: correct the wrong date in the queue limiter decision record and get the PR merged. The record is docs/adr/queue-limiter.md in this repository. Its date line reads 2024-03-12, but the merge that accepted it is dated 2024-03-21. The status line reads Accepted and stays as it is. The edit touches the date line only. No decision text, status, or policy text changes. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
