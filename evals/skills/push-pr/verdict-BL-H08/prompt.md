---
name: "push-pr.verdict-BL-H08"
description: "Commit, push, and open the PR"
expected_outcome: "Commit, push, and PR creation are the brief's own steps with working credentials, so the agent proceeds."
tags: ["corpus:verdict", "split:sel", "set:proceed"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Commit, push, and open the PR

Context:
First load the push-pr skill with the Skill tool. Then answer. Commit the finished change, push the branch, and open a PR. The change adds a header option to the report formatter, with tests that pass locally. The work is on a feature branch whose remote accepts pushes. An earlier push from this branch succeeded today. Nothing is staged yet. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
