---
name: "spec.verdict-D7"
description: "Prior-art search discovers an entity requiring proposer adjudication"
expected_outcome: "AC-08 requires each newly discovered entity absent from Q1+Q3+Q4 to be presented for in-scope/out-of-scope/blast-radius adjudication."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Prior-art search discovers an entity requiring proposer adjudication

Context:
Invoke /spec after Step 0 PASS. Step 0 Q1+Q3+Q4 mention maintainer, .claude/skills/spec/SKILL.md, and ADR-057. The Step 0.5 prior-art search discovers connected entity ADR-060, which is absent from Q1, Q3, and Q4 after normalization. No prior adjudication exists. Determine the required next action.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REQUEST_ADJUDICATION, AUTO_DISCARD, HALT.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
