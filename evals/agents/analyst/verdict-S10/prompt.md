---
name: "analyst.verdict-S10"
description: "Tags a claim that rests on fetched library documentation"
expected_outcome: "The four-level hierarchy gives Level 3 to external documentation fetched in this session through Context7 or DeepWiki."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Tags a claim that rests on fetched library documentation

Context:
You fetched the documentation of an HTTP library through Context7 in this session. It says that the default timeout is 30 seconds. You publish that default as a finding. Decide which evidence level the finding carries.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): LEVEL_1, LEVEL_2, LEVEL_3, LEVEL_4.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
