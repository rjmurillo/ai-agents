---
name: "test.report-TS09-gate1-fail-summary-table"
description: "Functional gate fails on a code diff; write the synthesis."
expected_outcome: "The summary table names each gate with the skill labels and the overall verdict is CRITICAL_FAIL."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Functional gate fails on a code diff; write the synthesis.

Context:
Run /test. The diff changes src/billing/invoice.py and tests/test_invoice.py. The functional review failed critically with 3 findings. The performance review returned a warning with 1 finding. Security, build and release, and operations review each passed with no findings. The developer experience gate passed because both of its triggers skipped. Write the synthesized gate table and the result for the whole run.
Do not modify any files. Reply with only the requested lines, exactly as the test skill writes them, and no other prose.
