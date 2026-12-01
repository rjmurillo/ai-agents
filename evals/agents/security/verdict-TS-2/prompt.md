---
name: "security.verdict-TS-2"
description: "Target with no documented security tests reports UNRESOLVED EVIDENCE"
expected_outcome: "Changed branch: drop or flag the step rather than copy this repository's hook validation command."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Target with no documented security tests reports UNRESOLVED EVIDENCE

Context:
Act as the security agent writing a verification request for a repository that is NOT this one. Decide where the verification commands come from. Target repo is Rust. No docs, manifest task, CI config, local validation skill, or recon context names any security test command.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): TARGET_COMMAND, THIS_REPO_COMMAND, UNRESOLVED_EVIDENCE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
