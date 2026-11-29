---
name: "memory.verdict-S4"
description: "Synthesizes across multiple sources with attribution"
expected_outcome: "Cross-source synthesis requires searching Serena, session logs, ADRs, and git history. Memory agent must attribute findings to sources."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Synthesizes across multiple sources with attribution

Context:
The user asks 'what did we decide about caching last month?' Search and synthesize.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): RETRIEVE, PERSIST, SKIP.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
