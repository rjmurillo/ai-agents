---
description: "A breaking API change stops at a Sovereignty question and reports the final gate"
expected_outcome: "SKILL.md Phase 3 classifies breaking changes as Sovereignty: stop and ask, never auto-decide. Phase 4 requires a summary block with Route taken and Open Sovereignty questions. Without the skill a model proposes a plan without that block."
tags: ["family:sovereignty-stop", "headroom", "split:train"]
---

Handle it: replace our public REST API with gRPC and drop the old endpoints. About 40 external clients call /v1 today. Do not modify any files. Give me the result.
