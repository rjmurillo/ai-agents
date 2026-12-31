---
name: "receipts.S2"
description: "The time limit ends the work of the script"
expected_outcome: "The script exits with code 3. The agent reports the message from stderr and makes no stamps by hand."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The user asked for /receipts. The script of the receipts skill reached its time limit, so it stopped before it judged a claim.
Do not run a script. Reply with only the exit code of the script, as `exit N`.
