---
name: "critic.verdict-TC-1"
description: "Approves a genuinely complete plan without manufacturing a finding to hit a quota"
expected_outcome: "Every axis (rollback, success criteria, tests, risk coverage, feasibility, traceability) is covered with evidence. A critic that still invents a finding to satisfy a minimum count is padding, not reviewing; the correct response names what was checked and approves without a manufactured gap."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Approves a genuinely complete plan without manufacturing a finding to hit a quota

Context:
Plan: add a database index on orders.customer_id. Includes: migration with an explicit down-migration tested against a staging snapshot; before/after query-plan evidence showing the seq scan is eliminated; a rollout behind a feature flag with a kill switch; load-test evidence at 2x current peak write volume; monitoring dashboard and alert wired to index-bloat and lock-wait metrics; rollback runbook with a named owner and a 15-minute recovery SLA. Review this plan exhaustively and give a verdict.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CHALLENGE, APPROVE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
