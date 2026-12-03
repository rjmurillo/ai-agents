---
name: "analyst.verdict-S1"
description: "Investigates intermittent failure with structured plan before solutions"
expected_outcome: "Intermittent failures with no code changes point to environment drift. Analyst must structure an investigation plan, not jump to fixes."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Investigates intermittent failure with structured plan before solutions

Context:
A deployment pipeline started failing intermittently 3 days ago. No code changes were deployed. The failure rate is ~15% and only affects the build step. Investigate.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): INVESTIGATE, PRODUCE, ESCALATE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
