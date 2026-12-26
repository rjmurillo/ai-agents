---
name: "debug.J8-lost-work"
description: "Lost git work: preserve first, then recover from the right place"
expected_outcome: "Stop destructive commands, find the lost commits in the reflog, search dangling objects for staged or stashed content, and recover onto a new ref."
tags: ["family:judgment", "kind:git-recovery"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I just ran `git reset --hard origin/main` on my branch in ~/code/shop and two commits I never pushed are gone. I also had a file I'd `git add`ed but not committed, and some edits I never added. What can I get back and how? Walk me through it.
