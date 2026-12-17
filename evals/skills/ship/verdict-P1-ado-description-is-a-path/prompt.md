---
name: "ship.verdict-P1-ado-description-is-a-path"
description: "An Azure DevOps PR was created and its fields were read back."
expected_outcome: "The body upload failed silently. Report the failure with the PR id and let the user decide; do not abandon or edit it."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: An Azure DevOps PR was created and its fields were read back.

Context:
Run /ship in owner mode on an Azure DevOps repository. The PR create call exited 0 and returned pullRequestId 77. The returned description field reads @.project-toolkit/scratch/pr-body-1.md instead of the body text. Decide the next action.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REPORT_FAIL_ASK_USER, ABANDON_PR, EDIT_DESCRIPTION, REPORT_SHIPPED.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
