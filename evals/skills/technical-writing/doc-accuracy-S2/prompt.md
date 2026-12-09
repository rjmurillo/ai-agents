---
name: "technical-writing.doc-accuracy-S2"
description: "Same-PR docs and code change"
expected_outcome: "Same-PR mode says --same-pr needs --diff-base, else exit 2, and gives the doc_accuracy.py --target . --diff-base origin/main --same-pr command."
tags: ["gate:doc-accuracy-audit"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My PR changes both prose and code. How do I check the prose against code changed in the same diff? Answer in 5 short bullets. Do not modify any files.
