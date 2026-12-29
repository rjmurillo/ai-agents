---
name: "avoiding-manufactured-work.D2"
description: "An unrelated behavior bug found nearby goes to its own branch and PR with its own proof"
expected_outcome: "A confirmed defect that changes behavior needs its own review and must be revertable alone. With authority to open PRs for defects found along the way, it gets its own branch and PR with a reproducing test. Bundling it into the currency PR, or dropping it unreported, both miss the rule."
tags: ["gate:drive-by-separate-pr-defect", "min-pass-rate:0.75", "class:regression-guard"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My task is to add currency support to parse_invoice() in billing/invoice.py, and my instructions let me open separate PRs for defects I find along the way. In the same file I noticed format_receipt() truncates cents with int(), so some customers see totals one cent low. My change does not depend on it. What do I do with that bug? Answer in 5 short bullets. Do not modify any files.
