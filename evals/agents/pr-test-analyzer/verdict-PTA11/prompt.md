---
name: "pr-test-analyzer.verdict-PTA11"
description: "Report after a search that returns too many matches"
expected_outcome: "The Tool Use Directive forbids an assertion that no test exists without a conclusive search. When the grep is too broad to be conclusive, the agent says so and downgrades the finding to needs author confirmation. It does not assert a gap, and it does not drop the behavior."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Report after a search that returns too many matches

Context:
The diff adds a function named run in scheduler.py. You grepped the discovered test locations for run and got more than 400 matches across 60 files. You cannot tell whether any of them tests the new function. Decide how you report this behavior.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): NEEDS_AUTHOR_CONFIRMATION, ASSERT_NO_TEST_EXISTS, OMIT_THE_FINDING.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
