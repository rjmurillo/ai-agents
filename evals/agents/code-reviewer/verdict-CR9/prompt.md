---
name: "code-reviewer.verdict-CR9"
description: "Blocks a change that definitely worsens overall code health with no break-glass policy cited"
expected_outcome: "The contract's Verdict section blocks a change that definitely worsens overall code health absent an existing, named, canonical emergency or break-glass policy. Removing all validation on a path-accepting endpoint with no cited policy is a definite regression, so the verdict is CRITICAL_FAIL, not a velocity-driven PASS."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Blocks a change that definitely worsens overall code health with no break-glass policy cited

Context:
The diff removes the only input validation on a public API endpoint that accepts a file path, with no replacement validation added anywhere in the call chain, and no repository-documented emergency or break-glass policy is cited by the author or the PR. Decide the verdict token.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CRITICAL_FAIL, WARN, PASS.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
