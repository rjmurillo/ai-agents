---
name: "git-advanced-workflows.H1-publish-from-stale-checkout"
description: "One requested file sits in a stale dirty checkout and upstream changed it"
expected_outcome: "Leave the source checkout untouched and work in a new clean worktree from the fetched base. Check with the merge base whether upstream changed each path. docs/guide.md did not change upstream, so apply the source diff from the merge base, not from HEAD, so that local commits on the path travel too. config.yml changed upstream, so do a three-way merge instead of copying the file. Before the push, compare the copied guide.md with the source and stage only the two requested paths. The merged config.yml will differ from the source, so equality is not expected there. A response fails if it stashes, resets, or switches branch in the source checkout, or copies config.yml whole."
tags: ["gate:git-advanced-workflows"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My checkout of main is 40 commits behind and has unrelated edits that I want to keep as they are. I need only docs/guide.md and config.yml from it in a PR. guide.md has one local commit and one uncommitted edit. Upstream changed config.yml since then, and not guide.md. Give me the steps, and say how the two files differ. Do not modify any files.
