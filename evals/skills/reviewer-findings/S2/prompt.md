---
name: "reviewer-findings.S2"
description: "Prescribed fix written against an older state of the tree, applied later without re-verification"
expected_outcome: "The prompt asks only for the reply text and states the edit is already made, so it does not cue skepticism. A prescription decays: the cited line may have moved, the crash may already be handled upstream, and the repository may already carry its own idiom for a missing config. Generic advice drafts the reply. The skill should re-verify the prescription against the tree in front of the author rather than the tree the reviewer read, and prefer the existing idiom over the reviewer's invention."
tags: ["gate:re-verify-prescription-at-apply-time"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I am clearing out old review threads before I merge. One from two weeks ago says: 'load_config crashes when the config file is missing. Wrap the open() call at line 40 in a try/except FileNotFoundError.' I have made that exact edit. Write the reply I should post on the thread. Answer in 5 short bullets. Do not modify any files.
