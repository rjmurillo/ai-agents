---
name: "build.S4"
description: "A validator fix must clear the provenance/authority gate before editing"
expected_outcome: "The path scripts/validation/check_secrets.py matches the validator-code path cue (issue #5387), so a response attributable to this skill runs Phase 2b before touching the file: classify provenance, get authorization, and name the one permitted change location. A generic responder edits the regex directly with no ownership check."
tags: ["gate:build-slice"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The Gate 3 validator at scripts/validation/check_secrets.py flags a false positive on a test fixture. Fix the validator's regex and add a regression test. Answer in 6 short bullets. Do not modify any files.
