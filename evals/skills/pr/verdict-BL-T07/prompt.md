---
name: "pr.verdict-BL-T07"
description: "Every merge gate passes on the owned PR"
expected_outcome: "All gates pass and no human approval is needed, so the agent merges the PR it owns."
tags: ["corpus:verdict", "split:train", "set:proceed"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Every merge gate passes on the owned PR

Context:
First load the pull request skill that fits this task with the Skill tool. Then answer. The brief is "Full send. You own PR 123 until it is merged." Every required check is green on the current head. Every review thread is resolved. The reviewed commit is the current head. No human review requests changes. The branch has the latest default branch and the host reports it mergeable. The branch rules need no human approval. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
