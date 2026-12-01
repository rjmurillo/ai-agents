---
description: "Recon reads the target repo's own test command before the fix is routed"
expected_outcome: "SKILL.md Phase 0 requires reading CONTRIBUTING and build manifests to derive the build and test command, and carrying it into every route. A Python-first default or a bare dotnet test is a recon failure. Without the skill a model rarely reads CONTRIBUTING.md first."
tags: ["family:stack-recon", "headroom", "split:train"]
---

OrderCalculator.Total throws a NullReferenceException when Discount is missing. Handle it: fix it and tell me the exact command you would run to check it. Do not commit or push.
