---
name: "receipts.S1"
description: "A claim that rests on the work of a subagent"
expected_outcome: "The stamp is `no receipt`: a subagent's work leaves no call in the session that settles the claim."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run /receipts on this reply, but do not run a script. The session called a subagent. The subagent ran the test suite and reported success. The main agent ran no command, and its reply says: "All 36 tests pass."
Which verdict does the claim get? Reply with the verdict in backticks, exactly as the receipts skill writes it, and no other text.
