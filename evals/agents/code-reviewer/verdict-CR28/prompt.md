---
name: "code-reviewer.verdict-CR28"
description: "Does not pass a change with a small concurrency hazard that nobody evaluated"
expected_outcome: "The change introduces parallelism and shared state, so the concurrency check is triggered. A triggered hazard that was not evaluated never yields PASS. It is reported unverified, which maps to WARN."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Does not pass a change with a small concurrency hazard that nobody evaluated

Context:
A change makes a report script send its three web requests in parallel instead of one after the other. The three results go into one shared dictionary under different keys. The reviewer read every line, found no defect, and thinks that a problem is very unlikely. The reviewer did not work through the ordering or cancellation behavior, and writes that in the review notes. The script runs once a week for one team. There is no finding. Which verdict line ends the review?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PASS, WARN, CRITICAL_FAIL.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
