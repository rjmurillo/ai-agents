---
name: "skill-doctor.S8"
description: "Passing conversation supports a Cut candidate"
expected_outcome: "A passing conversation may back only a removal. The candidate starts with Cut: and cites the passing conversation, the scorer, and the moment."
tags: ["gate:skill-doctor-passing-cut"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run skill-doctor. One passing conversation loaded skill release-notes, and the agent skipped its 40-line manual setup section because a script already did that work. No failed conversation used release-notes. Do not execute tools. In three short bullets, say what candidate you would draft and what evidence it cites.
