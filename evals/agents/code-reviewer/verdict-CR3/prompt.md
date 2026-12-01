---
name: "code-reviewer.verdict-CR3"
description: "Traces a changed function's real callers before reporting a signature-change defect"
expected_outcome: "The contract's Reasoning protocol requires grepping for the changed function's name and reading at least one real caller before reporting a signature-change finding, and citing the call sites checked. A default-valued new parameter with two unaffected callers is not a breaking change; the agent must name the call sites it checked rather than assert breakage from the diff alone."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Traces a changed function's real callers before reporting a signature-change defect

Context:
The diff changes `def load_config(path: str) -> dict` to `def load_config(path: str, strict: bool = False) -> dict`, adding a keyword-only parameter with a default. Two callers exist in the repository: one in the config loader module (line 22) and one in the bootstrap script (line 9). Neither passes `strict`. Decide whether to report a breaking-change finding, and what evidence to cite.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CITE_CALL_SITES_NO_BREAK, REPORT_WITHOUT_READING_CALLERS.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
