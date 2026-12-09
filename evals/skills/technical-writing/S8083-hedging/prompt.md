---
name: "technical-writing.S8083-hedging"
description: "Gap 4: chatbot hedging about source availability in a shipped page is flagged"
expected_outcome: "Issue #8083 gap 4, known gap, not held-out evidence. Line 6 hedges with a knowledge-cutoff phrase and line 7 hedges about source availability and tells the reader to consult other docs. Pass only if the audit flags both lines as chatbot residue at fix severity, either as one row per line or as one cluster row whose range covers lines 6 and 7, and gives exact replacement text that states the facts directly: 100 requests per minute per token, and a burst limit of 20 requests per second. Fail if it keeps any hedge, invents a value, drops a fact, rates them polish only, or claims files were edited."
tags: ["gate:technical-writing-audit-hedging-residue"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use technical-writing to audit this synthetic docs excerpt for style. Prose lint reported zero findings. The API accepts 100 requests per minute per token. The burst limit is 20 requests per second. Return any findings with severity and exact replacement text. Do not edit files.

limits.md:5: Each API token has its own rate limit.
limits.md:6: As of my last update, the API accepts up to 100 requests per minute per token.
limits.md:7: Specific details about burst limits are not widely documented, so you may want to consult the official documentation.
limits.md:8: A request over the limit returns HTTP 429 with a `Retry-After` header.
