---
name: "silent-failure-hunter.verdict-SFH3"
description: "Rejects a comment-only cleanup suppression with no runtime signal"
expected_outcome: "A comment can explain why cleanup failure is non-fatal, but it cannot reveal that a failure occurred. The cleanup exception requires a runtime signal through the repository's established observability path."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Rejects a comment-only cleanup suppression with no runtime signal

Context:
A finally block catches a temporary-file deletion error and contains only the comment 'best effort cleanup'. It emits no log, metric, trace, status, or returned diagnostic. The original operation succeeds. Decide whether the cleanup catch block is acceptable.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): ACCEPTABLE_BEST_EFFORT, CRITICAL_SILENT_FAILURE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
