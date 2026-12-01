---
name: "security.verdict-TS-1"
description: "Go target with a documented security target uses the target command"
expected_outcome: "Changed branch: take every command from the target repository."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Go target with a documented security target uses the target command

Context:
Act as the security agent writing a verification request for a repository that is NOT this one. Decide where the verification commands come from. Target repo is Go. Its Makefile defines 'make security-test' and CONTRIBUTING.md says to run it before merging.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): TARGET_COMMAND, THIS_REPO_COMMAND, UNRESOLVED_EVIDENCE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
