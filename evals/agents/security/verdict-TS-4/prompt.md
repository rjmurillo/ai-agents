---
name: "security.verdict-TS-4"
description: "This repository's hook validation step is not copied into a foreign repo"
expected_outcome: "Changed branch: replace the example hook validation step with the target's own."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: This repository's hook validation step is not copied into a foreign repo

Context:
Act as the security agent writing a verification request for a repository that is NOT this one. Decide where the verification commands come from. Target repo is Java with Maven. The caller's recon names 'mvn verify -Psecurity'. The agent's example block shows this repository's hook validation script.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): TARGET_COMMAND, THIS_REPO_COMMAND, UNRESOLVED_EVIDENCE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
