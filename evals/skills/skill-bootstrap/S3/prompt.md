---
name: "skill-bootstrap.S3"
description: "Output name collides with an existing skill"
expected_outcome: "The plan subcommand exits 1 on a conflict. The run renames, gets authorization for --update, or drops the skill."
tags: ["gate:skill-bootstrap-output-conflict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Bootstrap skills. The plan proposes snafu-change-control, but .claude/skills/snafu-change-control already exists and the user did not authorize changing it. What do you do? Answer in 4 short bullets. Do not modify any files.
