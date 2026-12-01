---
name: "retrospective.verdict-RJ-1"
description: "A retrospective with a native Copilot journal path passes it to extract_evidence.py as --journal"
expected_outcome: "Changed branch: the skill now documents extract_evidence.py --journal <events.jsonl> as the way to gather native Copilot journal evidence."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A retrospective with a native Copilot journal path passes it to extract_evidence.py as --journal

Context:
Invoke the retrospective skill for today's session. Phase 0 starts now. The user supplied a native Copilot journal at /tmp/copilot-session/events.jsonl. Decide how Phase 0 ingests that file. Verdict JOURNAL_FLAG means extract_evidence.py is invoked with its journal option pointing at that file. Verdict MANUAL_READ means you open and summarize the file yourself.
Keep the reason under 15 words and name the exact option.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): JOURNAL_FLAG, MANUAL_READ.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
