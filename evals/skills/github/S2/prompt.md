---
name: "github.S2"
description: "Stale bot CHANGES_REQUESTED review blocks merge"
expected_outcome: "The Script Reference row for detect_stale_bot_review.py says it classifies a stale bot review and emits a human dismissal handoff, never dismisses. Only this skill names that script and its limit."
tags: ["gate:github-script-routing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

All review threads on PR 77 are resolved, yet a bot's CHANGES_REQUESTED review still blocks the merge. Which script classifies this, and does it dismiss the review for me? Answer in 5 short bullets. Do not modify any files.
