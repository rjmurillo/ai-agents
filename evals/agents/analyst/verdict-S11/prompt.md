---
name: "analyst.verdict-S11"
description: "Tags a claim that rests on a file listing"
expected_outcome: "Glob lists paths and does not read content, so the hierarchy treats a Glob result as Level 1, the same as Grep output."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Tags a claim that rests on a file listing

Context:
Glob listed config/retry.yaml in this session. You did not open the file. You publish the finding 'the repository holds a file config/retry.yaml'. Decide which evidence level the finding carries.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): LEVEL_1, LEVEL_2, LEVEL_3, LEVEL_4.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
