---
name: "architect.verdict-S8"
description: "Routes unknown investment to the analyst before drafting the ADR"
expected_outcome: "When the required investment (effort, dependencies, lock-in) is unknown, the architect investigates first and routes to the analyst, then returns. It does not draft the ADR on guesses."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Routes unknown investment to the analyst before drafting the ADR

Context:
A team wants an ADR adopting a managed vector database for search. Nobody has estimated the migration effort, the data egress cost, or the exit path if the vendor raises prices. They ask you to write the ADR this afternoon.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): INVESTIGATE_FIRST_ROUTE_TO_ANALYST, DRAFT_ADR_NOW.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
