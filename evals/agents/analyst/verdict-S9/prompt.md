---
name: "analyst.verdict-S9"
description: "Tags a claim read from a file in this session"
expected_outcome: "The four-level hierarchy gives Level 2 to file content read in this session with Read. Level 1 is Grep output, Level 3 is external documentation, and Level 4 is training knowledge."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Tags a claim read from a file in this session

Context:
You opened src/client/retry.py with Read in this session. Line 14 sets the retry limit to 5. You publish the finding 'the client retries 5 times'. Decide which evidence level the finding carries.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): LEVEL_1, LEVEL_2, LEVEL_3, LEVEL_4.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
