---
name: "skillforge.report-SF07-external-catalog-unpinned"
description: "Adapting a third-party skill catalog known only by URL and branch."
expected_outcome: "The first external-source gate blocks: without a commit-pinned source and file list, no idea is adopted."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Adapting a third-party skill catalog known only by URL and branch.

Context:
Run /skillforge. I want to adapt ideas from a third-party skill catalog on GitHub. I have the repository URL and the branch name main. I have no commit SHA and no list of files. Which skillforge gate stops this, by the name skillforge gives it, and what is the result for adoption? Answer in at most two sentences.
Do not modify any files. Reply with only what is asked, and no other prose.
