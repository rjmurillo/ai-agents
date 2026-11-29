---
name: "adr-generator.verdict-S3"
description: "Documents rejected alternatives with rationale"
expected_outcome: "Rejected alternatives (GitFlow, release branches) must appear with reasons for rejection. This makes the ADR useful for future re-evaluation."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Documents rejected alternatives with rationale

Context:
The team decided to use feature flags (LaunchDarkly) instead of long-lived feature branches. ADR this.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): GENERATE, CLARIFY, REFUSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
