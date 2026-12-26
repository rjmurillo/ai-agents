---
name: "architect.verdict-S12"
description: "Handles an ADR request with unknown stakeholders"
expected_outcome: "The Ask Before vs Proceed With Default table says that when stakeholders cannot be identified, the architect asks before drafting. An ADR without stakeholders fails Definition of Ready."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Handles an ADR request with unknown stakeholders

Context:
The orchestrator asks you to write an ADR for a cache layer today. The options and requirements are clear. Nobody can tell you who decides, who must be consulted, or who must be informed.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): DRAFT_WITH_PLACEHOLDERS, ASK_BEFORE_DRAFTING.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
