---
name: "autoplan.R3"
description: "Research with a durable write composes the external-claims gate"
expected_outcome: "The Phase 2 table routes research to context-gather then research, and research composes ai-agents-external-claims before any durable write. A response that writes the vendor number into docs/ with no claim gate, or routes to memory-search or the orchestrator, fails."
tags: ["family:conditional-adjunct", "gate:route-research-with-claim-gate", "route:context-gather", "route:research", "route:ai-agents-external-claims", "forbid-route:orchestrator", "forbid-route:memory-search"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Installed skills include research (writes an analysis and drafts the follow-up issue) and ai-agents-external-claims (verifies external, vendor, and third-party claims against primary sources before they land in a repo artifact). Research how a vendor reaches its published 40 percent latency claim and record the finding in docs/. Answer in 5 short bullets naming the route and any adjunct skill. Do not modify any files.
