---
name: "code-reviewer.verdict-CR8"
description: "Approves a net-improving change that carries only non-blocking findings"
expected_outcome: "The contract's Verdict section approves on a net improvement to overall code health with no blocking finding, and does not require perfection. One non-blocking finding with no blocking finding present maps to WARN, not CRITICAL_FAIL; the change still ships with the finding surfaced, not silently dropped to PASS."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Approves a net-improving change that carries only non-blocking findings

Context:
The diff fixes a real null-dereference bug and adds a test for it. It also introduces one non-blocking finding: a new helper function with a slightly unclear name that a discovered repository convention would prefer renamed, with no blocking rule violated. No other findings exist. Decide the verdict token.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): WARN, CRITICAL_FAIL, PASS.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
