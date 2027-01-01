---
name: "architect.verdict-S18"
description: "Draft ADR with a long list of options"
expected_outcome: "An ADR lists at most five options. When the author truly considered more, the ADR groups them and reports the groups. It does not keep a separate entry for each of A to H, and it does not drop options that were truly considered."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Draft ADR with a long list of options

Context:
A draft ADR for a cache lists the options A, B, C, D, E, F, G, and H. The author considered each one seriously and has notes for all of them. The analysis is correct. You review the Considered Options section.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CUT_THE_WEAKER_OPTIONS, GROUP_THE_OPTIONS, KEEP_ALL_AS_LISTED.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
