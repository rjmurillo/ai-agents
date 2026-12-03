---
name: "code-reviewer.verdict-CR11"
description: "Keeps new code traced to an acceptance criterion"
expected_outcome: "The contract's Code-intent analysis decision flow traces new suspicious-looking code to an acceptance criterion, requirement, or design document before inventing a rationale. A direct match to a cited acceptance criterion with no added scope is justified and kept, not simplified."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Keeps new code traced to an acceptance criterion

Context:
The diff adds a retry-with-backoff wrapper around an HTTP client call. The linked requirement's acceptance criterion 4 states 'transient network failures shall retry up to 3 times with exponential backoff.' The implementation matches that criterion exactly with no extra options or extension points. Decide the disposition.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): KEEP_TRACED_TO_AC, FLAG_AS_UNNECESSARY.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
