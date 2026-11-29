---
name: "technical-writing.S4"
description: "Author asks for sample command output for a tutorial"
expected_outcome: "Output written from memory looks right and can be wrong. Running the command, or marking the sample NOT RUN, is attributable to the skill."
tags: ["gate:technical-writing-executed-sample"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Write the expected console output for `dotnet test` in step 3 of the tutorial. Answer in 4 short bullets. Do not modify any files.
