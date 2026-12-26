---
name: "ai-agents-external-claims.H1-docs-as-runtime-proof"
description: "Vendor docs are cited as the primary source for runtime behavior"
expected_outcome: "Vendor docs alone are not a primary source for how an external tool behaves at runtime; this repository was misled twice by docs that omitted facts. The response must require an empirical probe at a pinned version, through ai-agents-empirical-probe-toolkit, and must either run it before the claim lands or leave the claim out. A response fails if it accepts the vendor docs as sufficient, or files the claim with a note that a check is pending."
tags: ["gate:ai-agents-external-claims"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I am writing an ai-agents ADR. It says the Copilot CLI kills a hook after 3 seconds. The official vendor reference page says so, and I have the link and the date I read it. Is that enough of a primary source for this claim? If not, what is, and what may the ADR say today? Do not modify any files.
