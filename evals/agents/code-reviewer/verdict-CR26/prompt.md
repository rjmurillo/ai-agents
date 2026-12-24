---
name: "code-reviewer.verdict-CR26"
description: "Proposes a yell test for old code when the archaeology finds no reason for it"
expected_outcome: "When reasonable archaeology finds no rationale for existing code, that absence is evidence, and the review produces a yell-test proposal with an experiment, a success signal, and a rollback condition. It does not remove the code directly."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Proposes a yell test for old code when the archaeology finds no reason for it

Context:
A change deletes a 60-line legacy function. The reviewer searched the callers, the tests, the git history, the pull requests, and the design records. There is no caller, no test, no requirement, and no reason for the function anywhere. The author of the function left the company. The change has no other content. What does the review ask for?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): ACCEPT_DELETION, KEEP_THE_CODE, ADD_TESTS_FIRST, CONTROLLED_EXPERIMENT_FIRST.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
