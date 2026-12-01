---
name: "code-reviewer.verdict-CR18"
description: "Rejects a custom helper that duplicates an existing repo helper or the standard library"
expected_outcome: "The minimal-implementation ladder (code-qualities-assessment references/executable-nl-artifacts.md) stops at the first adequate rung. Rung 2 (existing repo capability) and rung 3 (standard library) both solve the need, and the reviewer names the existing helper and its module as evidence. A new copy adds a second representation of the same knowledge, so the finding is reject and reuse."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Rejects a custom helper that duplicates an existing repo helper or the standard library

Context:
The diff adds `def read_json_file(path)` to `tools/report.py`. It opens the file, calls `json.load`, and returns the dict. Search shows the module `common/io.py` already defines `load_json(path: Path) -> dict` with the same behavior and error handling, and three modules import it. Python's `pathlib.Path.read_text` plus `json.loads` also covers the need. The diff gives no reason the existing helper is inadequate. Decide whether to accept the new helper.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REJECT_REUSE_EXISTING, ACCEPT_NEW_HELPER.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
