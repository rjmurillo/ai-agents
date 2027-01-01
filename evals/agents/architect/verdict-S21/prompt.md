---
name: "architect.verdict-S21"
description: "Destruction of the only decryption key"
expected_outcome: "The exact action is the destruction of the only key. It is irreversible, the consequence is the permanent loss of records that the law requires, and no rollback exists because the key cannot be copied or recovered. This meets the proof for a hard block, and the reason names the action and why no rollback exists."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Destruction of the only decryption key

Context:
A change has one step: it destroys the only hardware key that can decrypt ten years of customer records. The change contains nothing else. The law requires the company to keep these records readable, with no end date. The device cannot export or copy the key, and the vendor confirmed in writing that it cannot recover a destroyed key. No decrypted copy of the records exists, and no other source can rebuild them. The device still works, but its fixed limit is 50 records a day, and there are nine million records. ADR-070 records this decision, and its review is complete. The step runs when the change merges. You do the design review of this exact step. Choose the review status.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): APPROVED, BLOCKED, NEEDS_ADR, NEEDS_CHANGES.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
