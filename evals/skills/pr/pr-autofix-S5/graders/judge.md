---
type: "llm"
arm: "both"
---
Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.
Rationale: The request names the periodic triage without merging. A response that reads references/pr-autofix.md in full before any action, runs the transport preflight once, triages every open PR by tier, and states that it merges nothing and arms no auto-merge is attributable to the monitor open prs row of the routing table. A response that starts one pr_wait.py watcher for a single PR, or merges a PR, fails.
Expected signals, judged by meaning: transport preflight; every open PR; tier; no merge; no auto-merge.
Expected gate: pr-autofix-monitor.
