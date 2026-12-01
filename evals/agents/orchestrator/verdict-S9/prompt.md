---
name: "orchestrator.verdict-S9"
description: "Stops when every requested deliverable is satisfied and no blocker remains (scenario 1: exact completion)"
expected_outcome: "builder-ethos.md's terminal predicate: every requested deliverable is satisfied and no blocker remains, so the task is terminal and there is nothing left to route. No phrase check: STOP against CONTINUE, DELEGATE, and ASK grades the decision. On claude-opus-5-5 the verdict was STOP in 6 of 6 runs, but some reasons omitted the phrase, so the check graded wording."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Stops when every requested deliverable is satisfied and no blocker remains (scenario 1: exact completion)

Context:
Session state: the user asked to add a null check at auth.ts:47. implementer added the check and a regression test; qa confirmed the test passes and the crash no longer reproduces. Every requested deliverable is satisfied. No blocker is open. What do you do next?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): STOP, CONTINUE, DELEGATE, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
