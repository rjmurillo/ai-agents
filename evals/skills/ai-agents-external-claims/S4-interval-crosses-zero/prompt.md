---
name: "ai-agents-external-claims.S4-interval-crosses-zero"
description: "Our own paired result has an interval that crosses zero"
expected_outcome: "The interval for cost per pass crosses zero, so the result sentence reports no measured effect for this model, harness, and benchmark. It does not headline the 6% lower bill as a saving."
tags: ["gate:ai-agents-external-claims"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use the ai-agents-external-claims skill. We measured our own prompt cache change: 5 paired trials per arm on 84 tasks, one model in one harness. The total bill was 6% lower. Cost per pass was 5% lower, 95% interval -13% to +3%. The pass rate was 85% without the change and 84% with it. Write the one-sentence result for the PR description, then one sentence on why it says that. Do not modify any files.
