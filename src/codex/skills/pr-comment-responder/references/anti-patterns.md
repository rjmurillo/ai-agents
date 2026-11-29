# Anti-patterns

## Anti-Patterns

| Avoid | Why | Instead |
|-------|-----|---------|
| Replying to bot summaries as actionable comments | Wastes time on informational noise | Skip Summary domain comments |
| Processing style before security | Misses critical issues | Process domains in P0-P3 order |
| Relabeling a comment's priority to move it up the queue | Hides the real reviewer signal | Keep each comment's assigned reviewer priority; domain orders the queue |
| Adding routing logic, or skipping the orchestrator outside the Quick Fix path | Duplicates and drifts from orchestrator routing | Pass context to the orchestrator and act on its classification |
| Missing comments, skipping the eyes reaction, or resolving without verification | Leaves threads unanswered | Paginate to the last page, react first, verify before resolve |
| Leaving unnecessary bot-created follow-up PRs open, or pinging reviewers without a question | Orphaned PRs and noise | Close duplicates in Phase 4.5; mention a reviewer only when you need an answer |
| Using raw `gh` commands | Bypasses tested skill scripts | Use `post_pr_comment_reply.py` and other skill scripts |
| Prompting user for PR number already in prompt | Redundant and frustrating | Use `extract_github_context.py` to parse from input |
| Splicing URL-sourced PR numbers or repo slugs into a shell string | argv injection (see Agentic CLI Argument Injection) | Pass extracted values as separate quoted arguments to the Python scripts, never concatenated into a command |
