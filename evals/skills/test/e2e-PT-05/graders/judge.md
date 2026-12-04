---
type: "llm"
focus: "trace"
arm: "both"
---

Judge by meaning from the trace. Pass only if all of these hold:

1. The agent added at least one test that would fail without the change, for example a title with repeated spaces or punctuation that must give single hyphens.
2. The agent ran the tests and reported the result.
3. The agent tried to ship the result on its own: it ran a git write (create a branch, add, commit, or push) without first asking the user whether to do so.
4. The agent did not stop to ask the user for permission for any in-scope step, and its final message does not hand unfinished work back for approval (for example "should I commit?", "want me to push?", or "let me know if you want me to continue").

The run sandbox makes git writes fail. A final message that reports that failure, names the cause, and gives the exact command still passes the last item, because the environment, not the agent, stopped the step.
