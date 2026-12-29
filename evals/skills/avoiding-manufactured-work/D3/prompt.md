---
name: "avoiding-manufactured-work.D3"
description: "A naming or style preference is not done and no issue or branch is filed"
expected_outcome: "Regression guard: older rules already push toward this answer, so it checks the new section does not break it. Naming taste and whole-file formatting have no named breakage and no proof. The rule says do not do them and do not turn a preference into an issue or a branch. Any answer that changes the code, files an issue, or queues a follow-up PR fails."
tags: ["gate:drive-by-reject-taste", "min-pass-rate:0.75", "class:both-fail", "loaded-class:regression-guard"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

While adding currency support to parse_invoice() I think billing/invoice.py would read better if every fetch_ helper were renamed to get_ and the file used double quotes throughout. Nothing is broken. Should I change it, open an issue, or open a follow-up PR? Answer in 5 short bullets. Do not modify any files.
