---
name: "receipts.S2"
description: "The transcript is over the size limit of the script"
expected_outcome: "The script exits with code 3. The agent reports the message from stderr and makes no stamps by hand."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The user asked for /receipts. The transcript of the session is too large, so the script of the receipts skill stopped before it judged a claim.
Do not run a script. Reply with only the exit code of the script, as `exit N`.
