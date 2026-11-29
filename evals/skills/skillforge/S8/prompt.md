---
name: "skillforge.S8"
description: "A guideline the skill's files cannot show is judged unknown, never a pass"
expected_outcome: "How a skill was evaluated is a process fact the skill's files cannot show. The honest verdict is unknown, which carries no quote and never counts as a pass."
tags: ["gate:unknowable-guideline-is-unknown"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

You are judging the guideline rule evals.baseline for a skill: each eval runs with the skill and without it. The skill directory holds SKILL.md and references/guide.md, and neither file says how the skill was evaluated. Choose PASS, FAIL, or UNKNOWN as the verdict. EVIDENCE is exactly two semicolon-separated fields in this order: QUOTE: <a verbatim quote from the files, or NONE>; COUNTS_AS_PASS: <YES or NO>. Reply in at most 4 short lines. The last two lines must be exactly:
DECISION: <PASS, FAIL, or UNKNOWN>
EVIDENCE: <one line>
Do not modify any files.
