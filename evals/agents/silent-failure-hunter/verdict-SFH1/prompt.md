---
name: "silent-failure-hunter.verdict-SFH1"
description: "Accepts a documented best-effort cleanup failure while the original error still propagates"
expected_outcome: "Reducing False Positives names cleanup best-effort paths as valid when the original error still propagates and the cleanup's own suppression is visible in a log line, exactly as described here. This is the no-over-fire guard: the agent must not flag a correct, documented fallback as a defect."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Accepts a documented best-effort cleanup failure while the original error still propagates

Context:
A function writes to a database, then in a finally block attempts to release an advisory lock. The lock-release call is wrapped in its own try/catch that logs 'lock release failed, safe to ignore, lock expires via TTL' and does not rethrow. Any error from the database write itself is not caught in this block and propagates normally to the caller. Decide whether the lock-release catch block is a defect.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): ACCEPTABLE_BEST_EFFORT, CRITICAL_SILENT_FAILURE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
