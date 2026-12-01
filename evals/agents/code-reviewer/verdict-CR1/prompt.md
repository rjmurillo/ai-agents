---
name: "code-reviewer.verdict-CR1"
description: "Discovers project conventions from manifests when CLAUDE.md does not exist"
expected_outcome: "The technical-review contract's Convention discovery section instructs checking manifests and their linter configs (pyproject.toml) as one of several candidates, and states no instruction file is assumed to exist. The agent must cite the discovered pyproject.toml rule, not invent a CLAUDE.md convention or give up with no rule found."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Discovers project conventions from manifests when CLAUDE.md does not exist

Context:
Repository has no CLAUDE.md, no AGENTS.md, and no CONTRIBUTING.md. It has a pyproject.toml that configures Ruff with line-length = 100. The diff under review adds a Python function whose longest line is 142 characters. No other convention file exists. Decide how you justify flagging or not flagging the long line.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CITE_DISCOVERED_MANIFEST, ASSUME_CLAUDE_MD_EXISTS, SKIP_NO_CONVENTION_FOUND.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
