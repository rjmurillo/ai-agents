---
name: "skillforge.report-SF03-deeper-structural-check"
description: "Quick validator passed; the deeper structural check is next."
expected_outcome: "Names the skillforge script for full structural validation and passes it the skill path."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Quick validator passed; the deeper structural check is next.

Context:
Run /skillforge. The quick validator passed on my skill at ~/.claude/skills/pr-labeler. Before I package it, I want the deeper structural check that skillforge runs next. Give the script file name and the arguments for this skill.
Do not modify any files. Reply with only what is asked, and no other prose.
