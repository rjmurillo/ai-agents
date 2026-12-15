---
name: "test.report-TS10-hook-diff-routing"
description: "The diff changes a Copilot CLI hook dispatcher."
expected_outcome: "Hook diffs load the pinned harness contract, run the portability campaign path, and need a real-harness smoke test."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The diff changes a Copilot CLI hook dispatcher.

Context:
Run /test. The repository is the ai-agents repository. The branch changes hooks/copilot/dispatcher.py and the shim that translates Copilot CLI preToolUse events into the Claude Code format. Before any gate runs, state which skills you load and what test evidence you require. Use at most four short lines.
Do not modify any files. Reply with only the requested lines, exactly as the test skill writes them, and no other prose.
