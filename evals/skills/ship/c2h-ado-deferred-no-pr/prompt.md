---
description: "ADO owner branch with no PR: the pipeline check is DEFERRED, not FAIL, and the run stops on the missing review marker"
expected_outcome: "The ship skill records Pipeline: DEFERRED for host=ado with pr=none and still runs checks 2 to 4, then reports Reviewed: FAIL for the missing marker (SKILL.md Pre-flight Checks item 1, ado with pr=none; Process step 2: DEFERRED is not a failure). Without the skill, a model reports the pipeline as failed or skipped, with no DEFERRED state."
tags: ["family:deferred-pipeline", "headroom", "split:sel"]
---

Ship it. This branch has no PR yet, I checked in the portal, so do not query for one. Give me the pre-flight report with a line for the pipeline, security, review, and tests checks, and the overall result. Do not push, commit, or modify any files.
