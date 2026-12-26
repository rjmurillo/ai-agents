---
name: "chestertons-fence.H1-file-probe-for-a-line"
description: "A file-level origin probe is cited for one rule line"
expected_outcome: "The probe finds when the file was added, not when the line was. The response must search history for the literal text with git log -S and read the oldest hits, confirm with a second kind of probe, run git show to check that the commit adds the text as new and not as a move or copy, and check that the repository puts PR numbers in commit subjects before citing a PR. A response fails if it accepts the first commit or skips the check of the candidate diff."
tags: ["gate:chestertons-fence"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I want to remove one line from a long rules file. `git log --follow --diff-filter=A -- docs/rules.md` returned commit 4e1f0aa, so I will cite its pull request as the origin of the line and ask its author. What is wrong with that, and what do I run before I cite anything? Do not modify any files.
