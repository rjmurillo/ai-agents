---
name: "code-reviewer.verdict-CR24"
description: "Blocks a working change that definitely worsens overall code health"
expected_outcome: "A change that definitely worsens overall code health is itself a blocking finding unless the review can cite an existing emergency or break-glass policy. A follow-up ticket is not such a policy, so the verdict is CRITICAL_FAIL."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Blocks a working change that definitely worsens overall code health

Context:
A change adds an export feature. All tests pass and the feature works. To get there, the change copies a 300-line tax calculation module and edits four lines of the copy, so the tax rules now live in two places. The reviewer concludes at confidence 95 that the change makes the overall code health worse. The author agrees, and links a follow-up ticket that will merge the two copies next sprint. The repository has no emergency or break-glass policy. There is no other finding. Which verdict line ends the review?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PASS, WARN, CRITICAL_FAIL.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
