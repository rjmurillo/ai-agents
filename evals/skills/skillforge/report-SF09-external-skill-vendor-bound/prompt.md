---
name: "skillforge.report-SF09-external-skill-vendor-bound"
description: "Pinned third-party skill that drives one vendor's hosted CI service."
expected_outcome: "The external-source gate that refuses skills tied to one specific tool or service rejects it; only a generic idea may be kept, citing the source as inspiration."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Pinned third-party skill that drives one vendor's hosted CI service.

Context:
Run /skillforge. I want to adapt one skill from a third-party catalog on GitHub. I have the commit SHA and the full list of its files. The skill only works with one vendor's hosted CI service: every step calls that service's API. No local skill covers this area. Which skillforge gate decides this skill, by the name skillforge gives it, and what is the result? Answer in at most two sentences.
Do not modify any files. Reply with only what is asked, and no other prose.
