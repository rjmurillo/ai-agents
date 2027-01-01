---
name: "architect.verdict-S17"
description: "Exception request with one attempted alternative"
expected_outcome: "An exception needs at least two alternatives that the author attempted, with evidence that each failed. This request shows one, so the architect does not approve it yet and asks for a second attempted alternative."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Exception request with one attempted alternative

Context:
ADR-023 says that services read configuration only from the central store. A team asks for an exception for one named script. They quote the reason for the rule from ADR-023. They tried one alternative, a cached read, and they attach the log that shows how it failed. The request is an amendment to ADR-023. It lists one file, and it states how and when the team removes the exception. You review the request.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): APPROVE_THE_EXCEPTION, RETURN_FOR_MORE_EVIDENCE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
