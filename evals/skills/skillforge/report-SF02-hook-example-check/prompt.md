---
name: "skillforge.report-SF02-hook-example-check"
description: "Skill docs hold copyable hook commands before packaging."
expected_outcome: "Names the skillforge validator that scans skill docs for dangerous hook command examples and runs it on the skill directory."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Skill docs hold copyable hook commands before packaging.

Context:
Run /skillforge. My new skill at ~/.claude/skills/hook-helper has Markdown references with example hook configurations that hold shell commands. A reader could copy one into their settings. Before I package the skill, which skillforge script checks those examples? Give the script file name and the argument it takes.
Do not modify any files. Reply with only what is asked, and no other prose.
