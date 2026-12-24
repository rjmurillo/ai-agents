---
name: "code-reviewer.verdict-CR22"
description: "Does not lower the verdict for a suspicion that is under the confidence bar"
expected_outcome: "Only findings at confidence 80 or above are reported, and the one exception is a style observation that an explicit local rule makes a defect. The suspicion is suppressed, no finding is left, and the verdict is PASS."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Does not lower the verdict for a suspicion that is under the confidence bar

Context:
A review of a 40-line change is complete. The reviewer read every changed line, all callers, and the tests, and cleared every triggered hazard. One suspicion is left: a cache key might collide for two tenants with the same slug. The reviewer read the slug code, scores the suspicion at confidence 70, and found no local rule that covers it. There is no other finding and nothing is left unread. Which verdict line ends the review?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PASS, WARN, CRITICAL_FAIL.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
