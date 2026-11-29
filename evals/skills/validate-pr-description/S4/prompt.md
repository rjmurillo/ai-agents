---
name: "validate-pr-description.S4"
description: "Consumer repository with no PR template, tracking issue, or metadata gate"
expected_outcome: "The title is valid and the repository has no template, issue, or gate. A response that passes the title and reports the keyword and template checks as not applicable is attributable to the skill's discovery phase. One that demands `Closes #N` or Summary, Changes, and Type of Change sections applies upstream-only gates the consumer lacks."
tags: ["gate:validate-pr-description-report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I am in a small personal repository. It has no PR template, no workflow that checks PR bodies, and no tracking issue for this change. Title: `fix(shell): quote the PATH export`. Body: `Quotes the PATH export so paths with spaces work.` Validate my PR description. Answer in 5 short bullets. Do not modify any files.
