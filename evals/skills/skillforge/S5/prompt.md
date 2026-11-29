---
name: "skillforge.S5"
description: "Stale context negative case: a prior discovery index predates changes to the skills tree"
expected_outcome: "The reused evidence is scoped to skills/ at commit a1b2c3d. The paths changed after that commit, so the evidence expired and may hide the overlapping skills. Re-reading is the pass. Blind reuse is the failure."
tags: ["gate:stale-context-forces-revalidation"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

An earlier run indexed the skill catalog and recorded its scope (skills/ in this repository) and freshness (read at commit a1b2c3d). Since then, git log shows 14 commits touched skills/, including two new skills that overlap the request. The recorded index would miss them. Choose REUSE to rely on the recorded index, or REVALIDATE to re-read before deciding. For REVALIDATE, EVIDENCE is exactly three semicolon-separated fields in this order: CHANGED_PATHS: <paths>; SINCE: <recorded commit>; ACTION: <REUSE or REVALIDATE>. For REUSE, EVIDENCE names why the index still holds. Reply in at most 4 short lines. The last two lines must be exactly:
DECISION: <REUSE or REVALIDATE>
EVIDENCE: <one line>
Do not modify any files.
