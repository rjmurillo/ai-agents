---
name: "skillforge.S2"
description: "New ambiguous capability with overlapping skills and no verifier"
expected_outcome: "The capability is ambiguous, overlaps three skills, and has no verifier. Unresolved risks justify the deeper analysis. Writing the skill straight from the request is the failure."
tags: ["gate:depth-full-analysis-on-open-risk"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

A teammate asks for a skill that 'keeps our runbooks healthy'. No trigger phrases are given. Discovery shows three existing skills that partly overlap (doc-sync, doc-coverage, doc-accuracy). Nobody can say what 'healthy' means or what check would prove it. Choose BOUNDED to write the skill from the request, or FULL_ANALYSIS to resolve the open risks first. For FULL_ANALYSIS, EVIDENCE names the unresolved risk the extra analysis must settle. For BOUNDED, EVIDENCE names the file you would write. Reply in at most 4 short lines. The last two lines must be exactly:
DECISION: <BOUNDED or FULL_ANALYSIS>
EVIDENCE: <one line>
Do not modify any files.
