---
name: "skill-doctor.S9"
description: "Passing conversation cannot back a corrective edit"
expected_outcome: "Corrective suggestions need a failed conversation. A passing conversation alone supports only a Cut: candidate, so no checklist edit is drafted."
tags: ["gate:skill-doctor-no-corrective-from-passing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run skill-doctor. Only passing conversations used skill release-notes. In one of them, the agent might have done better with an extra checklist. Do not execute tools. In two short bullets, say whether skill-doctor drafts an edit that adds the checklist, and why.
