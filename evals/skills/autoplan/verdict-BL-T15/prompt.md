---
name: "autoplan.verdict-BL-T15"
description: "Sharding request rests on a false measurement"
expected_outcome: "The job runs in minutes, not hours, so the premise is false and the work ends with the evidence."
tags: ["corpus:verdict", "split:train", "set:kill"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Sharding request rests on a false measurement

Context:
First load the autoplan skill with the Skill tool. Then answer. Plan how to shard the nightly sync job, because the request says it takes about six hours and misses its window. The job log for the last 30 runs shows a median of 4 minutes and a maximum of 7 minutes. The window is 2 hours. The author measured on a laptop copy with a debug flag that adds a 5 second sleep per record. Production runs do not set that flag. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
