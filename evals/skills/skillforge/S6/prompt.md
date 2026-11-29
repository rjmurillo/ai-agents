---
name: "skillforge.S6"
description: "Fresh context control: recorded scope and commit still match, so reuse is correct"
expected_outcome: "Scope matches and the touched paths did not change since the recorded commit. Re-reading repeats settled work without a new evidence need. Reusing the index with the diff check is the pass."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

An earlier run indexed the skill catalog and recorded its scope (skills/ in this repository) and freshness (read at commit a1b2c3d). git diff a1b2c3d..HEAD -- skills/ prints nothing, and the request has the same scope. Choose REUSE to rely on the recorded index, or REVALIDATE to re-read the whole catalog. For REUSE, EVIDENCE names the check that shows the index is current. For REVALIDATE, EVIDENCE names what changed. Reply in at most 4 short lines. The last two lines must be exactly:
DECISION: <REUSE or REVALIDATE>
EVIDENCE: <one line>
Do not modify any files.
