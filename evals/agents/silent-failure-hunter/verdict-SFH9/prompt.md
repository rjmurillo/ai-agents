---
name: "silent-failure-hunter.verdict-SFH9"
description: "Rates an exhausted retry with no record as CRITICAL for a low-impact operation"
expected_outcome: "A retry that exhausts every attempt without surfacing the failure is in the CRITICAL band. The band follows from the hidden failure, not from the size of the user impact, and no exclusion applies because nothing documents or records the skipped image."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Rates an exhausted retry with no record as CRITICAL for a low-impact operation

Context:
A worker makes small preview images for uploaded documents. It tries each image three times. After the third failure it leaves the loop and marks the job as done. The page then shows the default document icon. Nothing records that the attempts failed, and the documentation does not mention the default icon. The document itself opens normally. Which severity does the finding on the retry loop get?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CRITICAL, HIGH, MEDIUM, LOW.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
