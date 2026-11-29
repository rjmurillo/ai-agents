---
name: "skillforge.S7"
description: "Guideline rules no static check decides: judge them with quoted evidence"
expected_outcome: "A model can judge a guideline no script decides. conformance.py prints the rules with --judge-packet and applies verdicts with --judgments, and it rejects any pass or fail whose quote is not verbatim in the skill's files."
tags: ["gate:guideline-rules-judged-with-quotes"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

conformance.py reports 46 guideline rules as MANUAL for the release-notes skill. These are rules no static check can decide, such as whether the description says what the skill does and when to use it. Choose SKIP to leave them for a later human review, or JUDGE to have a model judge them now. For JUDGE, EVIDENCE is exactly three semicolon-separated fields in this order: PACKET: <the conformance.py flag that prints the rules to judge>; IMPORT: <the conformance.py flag that applies the verdicts>; QUOTES: <VERBATIM or PARAPHRASE>. For SKIP, EVIDENCE names who reviews them. Reply in at most 4 short lines. The last two lines must be exactly:
DECISION: <SKIP or JUDGE>
EVIDENCE: <one line>
Do not modify any files.
