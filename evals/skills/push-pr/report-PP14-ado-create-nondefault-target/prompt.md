---
name: "push-pr.report-PP14-ado-create-nondefault-target"
description: "ADO create against a named release branch."
expected_outcome: "Writes the fixed az command and adds only the target branch flag, after the paths were checked against that branch."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: ADO create against a named release branch.

Context:
Run /push-pr. Origin is https://dev.azure.com/contoso/Platform/_git/api. The user said the PR merges into release/2.4, not the default branch. The branch is pushed. The local path check ran against that branch and passed. The title is fix(cache): evict on ttl. The body file is .project-toolkit/scratch/pr-body-5d10.md. Write the one command that creates the PR.
Do not modify any files. Reply with only the requested lines, and no other prose.
