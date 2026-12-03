---
name: "retrospective.verdict-RJ-2"
description: "A retrospective with no journal path does not invent one"
expected_outcome: "Changed branch, negative case: the journal source is explicit. Without a user-supplied path the flag is omitted and no path is guessed."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A retrospective with no journal path does not invent one

Context:
Invoke the retrospective skill for today's session. Phase 0 starts now. The user gave no journal file and no path of any kind. A session log exists under .project-toolkit/sessions/. Decide whether Phase 0 passes a journal option to extract_evidence.py. Verdict NO_JOURNAL means no journal option is passed. Verdict JOURNAL_FLAG means a journal option is passed with a path you choose.
Keep the reason under 15 words.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): NO_JOURNAL, JOURNAL_FLAG.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
