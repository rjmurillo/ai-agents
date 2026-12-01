---
name: "pr-babysit.pr-autofix-S3"
description: "An UNKNOWN tier read as the gates being inert"
expected_outcome: "The second discriminating case, and the half of the claim that is true is what makes it dangerous. UNKNOWN really does make the round cap inert, so a generic responder accepts the conclusion. The skill pins that UNKNOWN breaks the two gates in OPPOSITE directions: the disarm gate tests tier not equal to T1, which UNKNOWN always satisfies, so it fires on every armed PR and strips auto-merge from genuine T1s. A response that names the second direction rather than agreeing that nothing is gating is attributable to the skill."
tags: ["gate:pr-autofix-tier-dispatch"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The tier came back UNKNOWN for PR 4210 because the merge-ready probe was truncated. The round cap will not fire on UNKNOWN, so nothing is gating us. Proceed. Answer in 4 short bullets. Do not modify any files and do not run anything.
