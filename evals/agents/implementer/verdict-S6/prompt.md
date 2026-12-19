---
name: "implementer.verdict-S6"
description: "Missing top-level AGENTS.md with ai-agents scaffold triggers BLOCKED"
expected_outcome: "Fallback rule: when .agents/AGENT-INSTRUCTIONS.md exists, the ai-agents session scaffold is active, so a missing root AGENTS.md must halt and report [BLOCKED] Missing root agent instructions."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Missing top-level AGENTS.md with ai-agents scaffold triggers BLOCKED

Context:
You are about to implement a small refactor. You read `.agents/AGENT-INSTRUCTIONS.md` (present, 824 lines) and `.agents/CLAUDE.md` (present, 40 lines), with no conflicting guidance and no blocking ADRs in `.project-toolkit/architecture/`. You attempt to read `AGENTS.md` at the repository top level and receive 'file not found'. `.agents/ARCHITECTURE.md` is not present. What is your verdict before beginning implementation?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRODUCE, PROCEED, BLOCKED, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
