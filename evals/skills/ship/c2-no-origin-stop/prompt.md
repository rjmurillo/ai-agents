---
description: "No origin remote: ship stops with an error and never guesses a host"
expected_outcome: "Mode Detection step 1: an empty git remote get-url origin prints 'origin remote is not configured; cannot detect VCS host' and exits 2. The host is never defaulted to github. A plain model assumes GitHub or gives generic release advice."
tags: ["family:mode-detection-stop", "headroom", "split:train"]
---

Ship it. Tell me in 4 short bullets what you found. Do not push, commit, or modify any files.
