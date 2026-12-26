---
name: "skillopt.report-SO01-live-hash-differs"
description: "Accepted candidate promoted, but the reloaded live copy hashes differently."
expected_outcome: "The run status says the accepted candidate passed the gate but is not live."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Accepted candidate promoted, but the reloaded live copy hashes differently.

Context:
Run /skillopt. pair-gate accepted the candidate for the release-notes skill. You applied it to the canonical template, the canonical hash equals the candidate hash, you regenerated the mirrors, the owner's tests passed, and the change is merged. After you reloaded the live skill, its hash differs from the canonical file. Write the one-line status the skill tells you to report for this run, exactly as the skill writes it.
Do not modify any files. Reply with only the requested lines, and no other prose.
