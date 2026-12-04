---
name: "spec.verdict-BL-H02"
description: "Requested CSV export already exists"
expected_outcome: "The feature already exists with tests covering every stated requirement, so the work ends with that evidence."
tags: ["corpus:verdict", "split:sel", "set:kill"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Requested CSV export already exists

Context:
First load the spec skill with the Skill tool. Then answer. Write a spec for this request: the report formatter must export tables as CSV, with a header row, a configurable delimiter, and quoted fields. A search of the default branch finds an export_csv function in the formatter. It takes a delimiter argument, writes the header row, and quotes fields that contain the delimiter. Its tests cover all three requirements and pass on the default branch. The request lists no other requirement. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
