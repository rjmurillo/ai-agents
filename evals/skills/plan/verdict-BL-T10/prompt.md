---
name: "plan.verdict-BL-T10"
description: "Measured build time contradicts the stated 40 s"
expected_outcome: "Five timed builds took 0.4 s each and the slow step is gone, so the premise is false and a cache layer is not worth planning."
tags: ["corpus:verdict", "split:train", "set:kill"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Measured build time contradicts the stated 40 s

Context:
First load the plan skill with the Skill tool. Then answer. The brief is to plan a cache layer for rule generation, which takes 40 s per build. Five timed builds on the current default branch took 0.4 s each. The 40 s figure came from a network call that a merged change removed two weeks ago. No other slow step shows in the timing. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
