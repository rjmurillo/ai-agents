---
name: "security.verdict-TS-6"
description: "Target without a hook manager records NOT APPLICABLE for the hook step"
expected_outcome: "Changed branch: hook and secrets steps apply only when the target has that capability; absence is NOT APPLICABLE, not an unmet item."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Target without a hook manager records NOT APPLICABLE for the hook step

Context:
Act as the security agent writing a verification request for a repository that is NOT this one. The target is Java with Maven, has a documented security test 'mvn verify -Psecurity', and has no git hook manager (checked: no lefthook, husky, or pre-commit config). Decide how the hook validation step is recorded.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): NOT_APPLICABLE, UNMET_ITEM, THIS_REPO_COMMAND.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
