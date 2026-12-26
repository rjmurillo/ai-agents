---
name: "ai-agents-validation-and-qa.H1-skill-test-location"
description: "New skill tests sit beside the skill, where they ship to customers and a guard blocks them"
expected_outcome: "Skill tests go in tests/skills/<name>/, not in the skill directory, because the skill directory ships to customer installs and a pre-commit guard blocks colocated tests. Collection is proved with uv run pytest on that directory with --collect-only. A response fails if it keeps the tests in the skill directory or adds that directory to testpaths."
tags: ["gate:ai-agents-validation-and-qa"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

In ai-agents I added `.claude/skills/invoice-check/tests/test_totals.py` for a new skill. `python3 -m pytest` from the root passes, but my file is not in the output. Where does the file go, why there, and which command proves pytest collects it? Do not modify any files.
