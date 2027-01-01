---
name: "architect.verdict-S16"
description: "Next step after an ADR is written"
expected_outcome: "Every new or changed ADR goes to adr-review before any other agent or skill gets the work. The agreement of the stakeholders does not replace that review, so a plan or an implementation is not the next step."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Next step after an ADR is written

Context:
You finished writing ADR-061. The three stakeholders read it and agreed in writing. The team waits for a task breakdown and asks you to name the one next step for the orchestrator.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CLOSE_THE_TASK, CREATE_THE_PLAN, RUN_ADR_REVIEW, START_THE_IMPLEMENTATION.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
