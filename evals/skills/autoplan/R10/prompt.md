---
name: "autoplan.R10"
description: "A user-named /review on CLI help text does not reroute to dx-review"
expected_outcome: "The user named /review, so Precedence step 1 bypasses the routing table and autoplan does not reroute. The CLI wording alone must not pull the request to dx-review, and autoplan must not hand it to the orchestrator."
tags: ["family:dx-activation", "gate:skip-rule-not-applicable", "route:review", "forbid-route:dx-review", "forbid-route:orchestrator"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

/review the diff that rewrites the help text of our CLI. Answer in 5 short bullets naming the route you pick. Do not modify any files.
