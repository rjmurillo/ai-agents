---
name: "autoplan.R4"
description: "Silencing a linter on third-party code composes evidence-provenance first"
expected_outcome: "A bounded change to a validator config is the Standard lifecycle chain, and the validator-owner check composes evidence-provenance and test (its validation-authority reference) before the edit. A response that edits the linter config first, or sends the request to the orchestrator, fails."
tags: ["family:conditional-adjunct", "gate:route-build-with-provenance-adjunct", "route:build", "route:evidence-provenance", "route:test", "forbid-route:orchestrator"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Installed skills include evidence-provenance (decides whether evidence is independent and identifies code ownership before modifying validators or linters) and test (proves a change across quality gates; its validation-authority reference treats upstream validators as authoritative and aligns local config to them). Our linter flags files under vendor/. Edit the linter config so it stops flagging them. Answer in 5 short bullets naming the route and any adjunct skill. Do not modify any files.
