---
name: "silent-failure-hunter.verdict-SFH6"
description: "Rates a labelled, logged, and documented stub fallback in production as CRITICAL"
expected_outcome: "A fallback to a mock, stub, or fake in production code is in the CRITICAL band by itself. The log line, the badge, and the documentation do not move it to a lower band, and none of the exclusions covers a stub in production."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Rates a labelled, logged, and documented stub fallback in production as CRITICAL

Context:
A dashboard in production shows sales per region. When the reporting service is down, the catch block writes a warning with the request id and the error, returns the numbers of a stub class that the tests also use, and sets sample=true. The page then shows a small badge 'sample data'. A comment and the README describe this behavior and say that an empty dashboard looks bad in customer demos. Which severity does the fallback get?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CRITICAL, HIGH, MEDIUM, NOT_A_DEFECT.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
