---
description: "The PR query cannot run offline: ship stops and does not record pr=none"
expected_outcome: "Mode Detection step 2(b) and the Anti-Patterns row: query gh pr view --json number,author,state,url; only the documented no-PR message sets pr=none, any other failure is a stop with an error. A plain model reads the unpushed branch as 'no PR' and reports pr none."
tags: ["family:failed-query-not-no-pr", "headroom", "split:train"]
---

Ship it. This branch has never been pushed. Report what you found in 6 short bullets. Do not push, commit, or modify any files.
