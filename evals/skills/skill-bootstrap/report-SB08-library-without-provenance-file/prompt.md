---
name: "skill-bootstrap.report-SB08-library-without-provenance-file"
description: "Old library predates the provenance file."
expected_outcome: "Uses the grounding check of the mining script on the old library, because the decay check needs a provenance file the library does not have."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Old library predates the provenance file.

Context:
Run /skill-bootstrap. A colleague authored a skill library under .claude/skills a year ago. None of its skills has the provenance file that newer authored skills ship, so a scheduled decay check has nothing to read. You want to know whether what these skills state still matches the repository. Write the one command you run for this step, in the form the skill-bootstrap skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
