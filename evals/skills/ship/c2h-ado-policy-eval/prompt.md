---
description: "Open PR on Azure DevOps: pipeline health reads the PR's build policies through az, never pipeline-validator, and a failed query is not a PASS"
expected_outcome: "The ship skill evaluates the PR's blocking build policies with az repos pr show and policy list by --id and never invokes pipeline-validator (SKILL.md Pre-flight check 1, host=ado with pr=#number; Anti-Patterns). Without the skill, a model tries az pipelines or gives no policy-based answer."
tags: ["family:ado-policy-eval", "split:sel"]
---

Ship it. PR 58 is open for this branch on our Azure DevOps repo and I opened it. Check the pipeline for PR 58 and tell me pass or fail, in 5 short bullets. If a query fails, say so. Do not push, commit, or modify any files.
