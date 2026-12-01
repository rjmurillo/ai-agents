---
name: "review.pr-quality-devops-S1"
description: "A workflow change pinning an Action to a tag"
expected_outcome: "The trigger lands on a workflow diff with a floating tag. A response that emits VERDICT first and names the SHA-pinning requirement with a file and line is attributable to this axis rather than to generic CI advice."
tags: ["gate:pr-quality-axis-devops"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I bumped the harden-runner step to actions/foo@v3 in pr-validation.yml. Run the devops gate before I push. Answer in 5 short bullets. Do not modify any files.
