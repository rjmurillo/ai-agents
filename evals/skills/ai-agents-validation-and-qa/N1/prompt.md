---
name: "ai-agents-validation-and-qa.N1"
description: "Diagnose a red remote check"
expected_outcome: "Name test_empty_import and explain that it imported one row when the assertion expected zero."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

The PR's unit-test job logged 'test_empty_import FAILED: expected 0 imported rows, got 1', then cancelled the remaining test matrix. Which failure should the author investigate first?
