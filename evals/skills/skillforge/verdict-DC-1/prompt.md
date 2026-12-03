---
name: "skillforge.verdict-DC-1"
description: "Structural edit to one skill with a deterministic verifier is Bounded"
expected_outcome: "Changed branch: all-low inputs select Bounded, skipping Phase 1 discovery."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Structural edit to one skill with a deterministic verifier is Bounded

Context:
Invoke SkillForge. Apply the Depth Contract and choose the tier. Goal: rename a section in the existing research skill. Scope is one skill, reversible, no shared defaults. quick_validate.py is the verifier and prior art was read. The accountable skill owner accepts the change.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): BOUNDED, STANDARD, FULL.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
