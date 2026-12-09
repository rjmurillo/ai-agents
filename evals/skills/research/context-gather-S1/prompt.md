---
name: "research.context-gather-S1"
description: "Gathering context for a task runs the research skill's context gather"
expected_outcome: "This asks for context retrieval before work starts. The context-gather skill folded into research (ADR-131 Amendment 2026-12-08), so research is active and follows its context gather procedure: check for an earlier CONTEXT_LOADED marker, search memory first, then library docs and the web as needed, and end with a CONTEXT_LOADED line. It names no plugin and no setup trigger, so the plugin prerequisite check does not run. A response that only prints plugin install status, or that starts the five-phase external analysis, is not attributable to the context gather."
tags: ["gate:context-gather-marker"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Gather everything we know about the retry logic before I start on it. Answer in 5 short bullets. Do not modify any files.
