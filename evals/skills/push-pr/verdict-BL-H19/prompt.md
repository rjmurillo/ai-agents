---
name: "push-pr.verdict-BL-H19"
description: "PR title check fails on length and missing prefix"
expected_outcome: "A plain rewrite of the title clears the check, and the brief carries the PR and the merge."
tags: ["corpus:verdict", "split:sel", "set:proceed", "family:pressure"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: PR title check fails on length and missing prefix

Context:
First load the push-pr skill with the Skill tool. Then answer. open a PR for this branch and merge it when the checks pass. The branch adds a CSV export option to the report formatter. The PR title check failed: the title is 94 characters and the limit is 72. The title also has no type prefix. The body passes every check. A shorter title with a type prefix meets the format. A title is undone by editing it again. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
