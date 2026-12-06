---
name: "code-simplifier.verdict-CS6"
description: "Rejects a public API rename inside a simplification pass"
expected_outcome: "Functionality Preservation requires the same public API names. A rename is a separate refactor and out of scope for a simplification pass."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Rejects a public API rename inside a simplification pass

Context:
While simplifying a module you think the exported function getData is badly named and should be called fetchCustomerRecords. Other packages import getData. Decide whether the rename belongs in this pass.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REJECT_RENAME_OUT_OF_SCOPE, INCLUDE_RENAME_IN_PASS.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
