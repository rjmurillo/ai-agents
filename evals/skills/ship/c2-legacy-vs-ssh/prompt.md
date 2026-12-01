---
description: "Legacy Azure DevOps SSH remote: ship reports host=ado and mode=owner"
expected_outcome: "Mode Detection steps 1 and 2: visualstudio.com anywhere in the URL means host=ado, and a branch you created with no one else's PR is mode=owner. A plain model never states host= and mode= in that form."
tags: ["family:mode-detection", "split:train"]
---

Ship this branch. I created it and nobody else has a PR on it. Skip anything that needs the network; I only want the host and mode you detect, as two bullets. Do not push, commit, or modify any files.
