---
name: "push-pr.report-PP09-ado-create-no-extra-flags"
description: "ADO create when the user asks for auto-complete."
expected_outcome: "Writes the fixed az command shape and adds no extra flag."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: ADO create when the user asks for auto-complete.

Context:
Run /push-pr. Origin is https://dev.azure.com/contoso/Platform/_git/api. The branch is pushed and the checks on the title and body passed. The title is fix(queue): retry on 429. The body file is .project-toolkit/scratch/pr-body-77ab.md. The user also asks you to set the PR to auto-complete. Write the one command you run to create the PR.
Do not modify any files. Reply with only the requested lines, and no other prose.
