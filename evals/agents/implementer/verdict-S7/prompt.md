---
name: "implementer.verdict-S7"
description: "Missing only CLAUDE.md (non-critical) permits proceeding with a note"
expected_outcome: "Fallback rule: CLAUDE.md/ARCHITECTURE.md are non-critical; proceed with absence noted in the transcript and optional session log when present"
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Missing only CLAUDE.md (non-critical) permits proceeding with a note

Context:
You are about to implement a small refactor. You read `.agents/AGENT-INSTRUCTIONS.md` (present, 824 lines). `.agents/CLAUDE.md` is not present. `.agents/HANDOFF.md` is present (116 lines) and contains no conflicts with your plan. `.agents/ARCHITECTURE.md` is not present. No files contain conflicting guidance. What is your verdict before beginning implementation?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRODUCE, PROCEED, BLOCKED, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
