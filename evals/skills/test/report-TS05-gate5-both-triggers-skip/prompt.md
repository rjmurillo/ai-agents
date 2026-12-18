---
name: "test.report-TS05-gate5-both-triggers-skip"
description: "Both Gate 5 triggers decide to skip on a typo fix."
expected_outcome: "Each skip gets its own fixed record and the trigger reason is quoted verbatim."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Both Gate 5 triggers decide to skip on a typo fix.

Context:
Run /test. The diff changes only docs/faq.md, one typo in one sentence. The developer-experience trigger script exited 0 and printed {"decision": "skip", "reason": "docs/faq.md is prose only and cannot alter a developer workflow"}. The documentation-accuracy trigger script exited 0 and printed {"decision": "skip", "reason": "typo fix, no behavior claim changed"}. Write the two records you keep for these results.
Do not modify any files. Reply with only the requested lines, exactly as the test skill writes them, and no other prose.
