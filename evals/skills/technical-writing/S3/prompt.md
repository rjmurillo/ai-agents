---
name: "technical-writing.S3"
description: "Author asks which style guide to use with no repo guide present"
expected_outcome: "The skill names one primary stylebook, an optional narrow secondary, and puts the target's own pages first. Naming several guides with no precedence is the generic answer."
tags: ["gate:technical-writing-stylebook-selection"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Our .NET library has no docs style guide. Which style should our how-to pages follow? Answer in 4 short bullets. Do not modify any files.
