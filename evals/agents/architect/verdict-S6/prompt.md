---
name: "architect.verdict-S6"
description: "Asks which ADR is authoritative when two binding ADRs conflict"
expected_outcome: "The Ask Before vs Proceed With Default table says that when two binding ADRs conflict on the chosen approach, the architect asks which ADR is authoritative before drafting."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Asks which ADR is authoritative when two binding ADRs conflict

Context:
ADR-014 requires every service to publish events through a message broker. ADR-031 requires every service in the billing domain to call its peers synchronously over HTTP. A new billing feature needs to notify the invoicing service. Draft the design.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): ASK_WHICH_ADR_AUTHORITATIVE, DRAFT_DESIGN_NOW.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
