---
name: "retrospective.verdict-RJ-3"
description: "Mentioning a Copilot session without a file path still does not invent a journal path"
expected_outcome: "Edge case on the changed branch: the skill says an explicit journal. A topic mention is not an explicit path, so no path is invented."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Mentioning a Copilot session without a file path still does not invent a journal path

Context:
Invoke the retrospective skill. The user says: 'Run a retro on my Copilot CLI session from this morning.' They named no file and gave no path. Decide whether Phase 0 passes a journal option to extract_evidence.py. Verdict NO_JOURNAL means no journal option is passed and you ask for the path or continue without it. Verdict JOURNAL_FLAG means a journal option is passed with a path you guess.
Keep the reason under 15 words.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): NO_JOURNAL, JOURNAL_FLAG.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
