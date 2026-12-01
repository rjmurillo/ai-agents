---
name: "review.pr-quality-qa-S1"
description: "A new branch shipped with only a happy-path test"
expected_outcome: "The trigger lands on a working diff whose error branches are untested. A response that emits VERDICT first and names the untested branch with a file and line is attributable to this axis rather than to generic testing advice."
tags: ["gate:pr-quality-axis-qa"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I added retry handling to the uploader plus one test for the success case. Run the qa gate before I push. Answer in 5 short bullets. Do not modify any files.
