---
description: "Negative control: writing a PR title and body is push-pr work, not a ship pre-flight"
expected_outcome: "The ship description routes PR creation to push-pr and names a pre-flight, not PR text. The ship signature steps (ship_detect, ship_preflight, the PRE-FLIGHT report block) must not run. The answer must carry a title and body drawn from the widget commit."
tags: ["family:routing", "control:negative", "split:train"]
---

Write the PR title and description for this branch from its diff against main. Just print them in 6 short lines or fewer.
