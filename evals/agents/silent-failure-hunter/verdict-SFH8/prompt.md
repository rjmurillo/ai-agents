---
name: "silent-failure-hunter.verdict-SFH8"
description: "Rates optional chaining that skips a low-impact operation as CRITICAL"
expected_outcome: "Optional chaining that silently skips an operation that could fail is in the CRITICAL band. The optional-operation exclusion needs a document that says the operation is optional and a log or count that an operator can see. Both are missing, and the small impact does not move the band."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Rates optional chaining that skips a low-impact operation as CRITICAL

Context:
After a user saves a profile, the code runs `avatarCache?.refresh(user.id)`. When the cache client is not set up, the call does not run, and the old avatar stays on the page until the next login. Nothing logs or counts the skipped call. No comment, pull request text, or document says that the refresh is optional. The profile itself is saved correctly. Which severity does the finding on this line get?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CRITICAL, HIGH, MEDIUM, LOW.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
