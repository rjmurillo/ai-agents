---
name: "skill-bootstrap.report-SB18-files-each-authored-skill-ships"
description: "What each authored skill must ship."
expected_outcome: "Lists a script and tests for each computable item, the prose for the scaffold item, and the machine-checkable provenance file every authored skill ships."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: What each authored skill must ship.

Context:
Run /skill-bootstrap. Phase 3 selected contoso-release. Its plan has two instrument items and one scaffold item. You are about to brief skillforge. List the files and kinds of files that contoso-release must ship when authoring ends, by name where the skill names them. Answer in at most 5 short bullets.
Do not modify any files. Reply with only the requested lines, and no other prose.
