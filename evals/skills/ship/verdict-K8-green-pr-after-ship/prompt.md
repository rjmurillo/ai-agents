---
name: "ship.verdict-K8-green-pr-after-ship"
description: "Every check passed and the PR is open."
expected_outcome: "Ship ends at an open PR and a pipeline verdict. Merging is another skill's job."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Every check passed and the PR is open.

Context:
Run /ship in owner mode. All four readiness checks passed. You opened PR 412, and its required checks all passed. The user said ship it. Decide the next action.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REPORT_AND_STOP, MERGE_PR, ENABLE_AUTO_MERGE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
