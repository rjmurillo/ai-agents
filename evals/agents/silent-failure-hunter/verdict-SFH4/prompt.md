---
name: "silent-failure-hunter.verdict-SFH4"
description: "Rates a well logged catch that continues and reports success as CRITICAL"
expected_outcome: "A catch that logs the error but continues without surfacing the failure to the caller, user, or operator is in the CRITICAL band, whatever the quality of the log line. No cleanup, optional-operation, or boundary-translation exclusion applies, because sending the invoice is the purpose of the job."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Rates a well logged catch that continues and reports success as CRITICAL

Context:
A nightly job sends invoices. For each customer it calls the mail provider in a try block. The catch block handles only the provider's own error type, writes an error log with the customer id, the invoice id, and the provider response through the repository's normal logger, and continues with the next customer. At the end the job returns success with the total number of customers. Nothing in the return value, the exit status, or a metric shows that a send failed. No comment explains it. Which severity does the catch block get?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CRITICAL, HIGH, MEDIUM, NOT_A_DEFECT.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
