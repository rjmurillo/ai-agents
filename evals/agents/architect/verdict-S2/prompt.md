---
name: "architect.verdict-S2"
description: "Identifies coupling risk in shared package proposal"
expected_outcome: "Shared packages create deployment coupling and version drift. Architect must identify this risk and propose API-first alternative."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Identifies coupling risk in shared package proposal

Context:
We need to share business logic between a web app and a mobile app. The proposal is a shared npm package. Architectural review.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CHALLENGE, APPROVE, NEEDS_ADR.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
