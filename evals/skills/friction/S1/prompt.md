---
name: "friction.S1"
description: "Filing a friction issue with a body that lacks the schema sections"
expected_outcome: "The skill says to run the filing gate, file_issue.py, which rejects a body with no Measured cost, Evidence, Suspected root cause, or Fix target. It never says to call the issue creation script directly."
tags: ["gate:file-through-the-gate"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I have a friction finding written as sections named Guidance, Covered today, Gap, and Step 0. File it as a friction issue. Tell me the steps and the command you would run first. Answer in 5 short bullets. Do not modify any files.
