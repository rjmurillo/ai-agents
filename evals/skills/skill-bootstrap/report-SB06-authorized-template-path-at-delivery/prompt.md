---
name: "skill-bootstrap.report-SB06-authorized-template-path-at-delivery"
description: "Phase 6 with a user-authorized template path."
expected_outcome: "Runs the boundary final check and passes the user-authorized templates/skills/ directory as a permitted write path."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Phase 6 with a user-authorized template path.

Context:
Run /skill-bootstrap. This repository renders skills from a template directory. In Phase 1 the user authorized the canonical path templates/skills/ for writes. The run wrote contoso-release under .claude/skills and its template under templates/skills/. The boundary record is at /tmp/sb-run/snap.json. Write the final boundary command so that the authorized template writes do not count as violations. Write the one command you run for this step, in the form the skill-bootstrap skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
