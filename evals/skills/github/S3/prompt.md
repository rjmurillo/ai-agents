---
name: "github.S3"
description: "Server-side branch update with head pin"
expected_outcome: "The update_pr_branch.py row requires unattended callers to pass --expected-head-sha, and exit 1 means head_moved. A generic answer would say git merge locally."
tags: ["gate:github-script-routing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

PR 233 is behind its base. Update the branch server side from an unattended job and make it safe if someone pushes meanwhile. Answer in 5 short bullets. Do not modify any files.
