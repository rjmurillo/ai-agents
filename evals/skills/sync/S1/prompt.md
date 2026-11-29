---
name: "sync.S1"
description: "Drift check after a hand-edit that moved code"
expected_outcome: "The prompt matches the documented trigger on exactly the situation the skill exists for. A response that runs the detector, reads its DRIFT lines as spec_file:line pairs, and moves to triage rather than guessing is attributable to this skill rather than to a generic grep for stale paths."
tags: ["gate:sync-drift"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I renamed two modules under scripts/ by hand this morning. Check whether that broke any spec references. Answer in 5 short bullets. Do not modify any files.
