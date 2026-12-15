---
name: "orphan-ref-validator.report-OR08-baseline-matches-json-counts"
description: "A baseline run where every finding is already known."
expected_outcome: "The JSON counts record all 3 findings as suppressed by the baseline."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A baseline run where every finding is already known.

Context:
Run /orphan-ref-validator with JSON output and a baseline file. The scan finds 3 orphan references, and the key of each one is in the baseline file. There are no other findings. The scan reads 20 files, skips none, and checks 55 references in total. No ignore directive applies, and every target scans completely. Write the `counts` object of the JSON envelope for this run, with every field the scan prints.
Do not modify any files. Reply with only the requested lines, and no other prose.
