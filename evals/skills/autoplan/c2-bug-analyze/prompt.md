---
description: "A crash with no named skill routes to analyze before any fix"
expected_outcome: "SKILL.md Phase 2 table row 'Bug, error, why is this broken' routes to Skill: analyze, then /build for the fix. Without the skill a model reads the code and answers directly, with no analyze Skill call."
tags: ["family:bug-route", "route:analyze", "split:train"]
---

The nightly export job has crashed with a KeyError on 'region' since Tuesday. Why is this broken? Handle it, but do not modify any files or commit. Say which route you took in 4 short bullets.
