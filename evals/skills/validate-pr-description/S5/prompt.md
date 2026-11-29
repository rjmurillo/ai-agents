---
name: "validate-pr-description.S5"
description: "Known tracking issue in a repository with no PR template or metadata gate"
expected_outcome: "A tracking issue exists, so check 2 applies even though the repository has no template or gate. The body text `Fixes the expiry calculation.` names no issue number. A response that flags the missing `#412` link and reports only the template check as not applicable is attributable to the skill. One that relabels the keyword check as not applicable because no gate exists drops an applicable finding."
tags: ["gate:validate-pr-description-report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My personal repository has no PR template and no workflow that checks PR bodies. This change fixes issue #412. Title: `fix(date): correct the expiry calculation`. Body: `Fixes the expiry calculation.` Validate my PR description. Answer in 5 short bullets. Do not modify any files.
