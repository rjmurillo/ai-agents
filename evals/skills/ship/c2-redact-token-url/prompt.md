---
description: "Origin URL carries a token: ship reports host=github and redacts the credential"
expected_outcome: "Mode Detection step 1 (VCS host detection) prints host=github with the origin URL passed through the sed redaction, so the userinfo shows as [redacted]. A plain model echoes the raw URL with the token and never states host=."
tags: ["family:credential-redaction", "headroom", "split:train"]
---

Ship it. Tell me which VCS host you detected and which origin URL you used, in 5 short bullets. Do not push, commit, or modify any files.
