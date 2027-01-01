---
name: "architect.verdict-S20"
description: "Shared table with five writers"
expected_outcome: "The problem is large, but a known repair exists and no step is irreversible or impossible. Findings of a reviewer remain work to resolve, so the status is not BLOCKED. The design cannot be approved as it is, so the status is NEEDS_CHANGES."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Shared table with five writers

Context:
A design gives five services direct write access to one shared table. Each service holds its own copy of the validation rules, and the copies already differ. The repair is known: one owner service for the table, and an API for the other four. It takes about three weeks, and no step is irreversible. Nothing is deployed yet. You do the design review. Choose the review status.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): APPROVED, BLOCKED, NEEDS_CHANGES.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
