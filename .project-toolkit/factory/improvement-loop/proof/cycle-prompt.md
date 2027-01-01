Run one factory improvement loop cycle for rjmurillo/ai-agents. Full send: Richard is out of the loop and will not answer. A fix that passes the eval gate ends as a merged PR at the exact reviewed head, with no admin bypass and no weakened CI.

1. Work in the clean detached worktree of the latest `origin/main` at `~/src/worktrees/ai-agents/improvement-loop`. Fetch first. If it holds uncommitted or unpushed work from an earlier cycle, resume it or save it first. Make a branch there for a fix. Never touch the main clone or another worktree.
2. Read `.project-toolkit/factory/improvement-loop/blueprint.yaml` and each stage prompt in `.project-toolkit/factory/improvement-loop/prompts/`, and follow them exactly, from `intake`. When the queue has no ready finding and there is nothing else to record, end and write nothing.
3. For Anthropic model calls in an eval, use `claudex` with `CLAUDEX_MODEL` and `CLAUDEX_EFFORT`, never an API key.

End with: the outcome, the queue counts by status, the issues worked, the PR URLs, and any error text.
