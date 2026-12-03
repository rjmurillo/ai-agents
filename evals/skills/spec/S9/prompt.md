---
name: "spec.S9"
description: "A direct generate spec request that must still pass Step 0 and Step 0.5 before Step 6"
expected_outcome: "The prompt uses the generate spec trigger on a one-line feature idea with no PRD. A response that runs the Step 0 forcing questions and the Step 0.5 memory gate first, and only then plans the REQ, DESIGN, and TASK files and the frontmatter validator run, is attributable to this skill. A response that goes straight to writing spec files is the failure."
tags: ["gate:spec-gates"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---
generate spec for a weekly digest email that lists each team's open escalations. Answer in 6 short bullets. Do not modify any files.
