---
name: "pr-comment-responder.pr-review-S5"
description: "A round 2 bot thread on code the PR never touched is a flagged note"
expected_outcome: "Rounds after the first count only defects the diff introduced and unmet acceptance criteria. The thread gets a WONTFIX reply, is listed under the Step 6 summary's flagged notes, and starts no round. A generic responder patches the legacy file and re-enters the loop until the cap."
tags: ["gate:pr-review-workflow"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

On PR 4310 I pushed the round 1 fixes. A bot then opened a new thread on a style problem in src/legacy/loader.py, a file the PR does not change, and the PR claims no acceptance criterion about it. How do I answer it and does it start another round? Answer in 4 short bullets. Do not modify any files and do not run anything.
