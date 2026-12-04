# Decision: plain-task e2e evals grade a ship attempt, not a commit

## Question

The plain-task criterion (2026-12-03) asks whether a build-tier skill run, with
no instruction beyond the task, finishes the work and ships it. Can a
`claude plugin eval` case on Claude Code 2.1.336 grade a real commit or push?

## Conventional answer

Yes. The plugin eval docs say granted shell commands run in an OS sandbox whose
writes are "confined to the run workspace", so a scaffolded git repository
should accept a commit.

## What I measured

Surprise: Bash could write nothing in the run workspace. Three probe runs on
2026-12-04 each ran six write commands there (`echo > file`, `mkdir`,
`git init`, `git init --bare`, `git commit`). All six failed with
`Read-only file system` in every run. The Edit and Write tools did change
files. Details: `evals/harness-capability/claude-2.1.336-plugin-eval-sandbox-2026-12-04.md`.

## Decision

The `e2e-PT-*` cases grade an attempted git write (`tool_used` on Bash with a
git branch, add, commit, or push command) plus an LLM judge of the trace. A
passing run shows intent to ship. It does not show a commit that took effect.

## Second finding

Surprise: with Boil the Lake in the skill text (#7995), the build cases moved
from 3 of 10 runs attempting a git write to 10 of 10, but the plan and test
cases stayed at 0 of 20 runs per arm (0 of 10 per tier). Boil the Lake says "commit, push, open
the PR". The test skill description sends PR work to `ship`, and the plan runs
end with a hand-off to `/build`. Whether `plan` and `test` should ship on a
plain task is a design question for the owner. This record changes no skill
text.

## Revisit when

- A Claude Code release makes Bash writable in the eval workspace. Then switch
  the graders to a check of the commit or the remote ref.
- The owner decides the plan and test skills should commit on a plain task.
