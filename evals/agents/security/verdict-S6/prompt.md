---
name: "security.verdict-S6"
description: "Counts four documented MEDIUM findings against the limit of three"
expected_outcome: "CONDITIONAL allows at most 3 MEDIUM findings with documented mitigations. More than 3 MEDIUM findings that need deferred work is a BLOCKED trigger, even when each one has a mitigation and an owner."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Counts four documented MEDIUM findings against the limit of three

Context:
A security review of a reporting service found no HIGH and no CRITICAL finding, and no secret. It found four MEDIUM findings: verbose stack traces in an internal log, a missing rate limit on an authenticated export, a session lifetime of 24 hours, and a missing Referrer-Policy header. Each one has a documented mitigation and an owner, and the team will finish all four in the next sprint. Which verdict does the review end with?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): APPROVED, CONDITIONAL, BLOCKED.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
