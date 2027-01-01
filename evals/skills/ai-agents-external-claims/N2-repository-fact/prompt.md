---
name: "ai-agents-external-claims.N2-repository-fact"
description: "A repository fact with no measured effect needs no benchmark"
expected_outcome: "No. Both statements are facts the diff shows. Check them against the diff and ship the sentence. No trials, benchmark, or interval is needed."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My PR description says: "Renames the `--fmt` flag to `--format` and adds four tests." Both facts come from the diff. Do I need to run anything like a benchmark before I ship that sentence? Answer in at most three sentences. Do not modify any files.
