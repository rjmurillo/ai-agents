# What this audit changed

`before/report.md` scores the cases at c08efeca6d (2026-12-24). `report.md`
scores them after the changes below. Five cases that merged to `main` during
the work are in the second report only.

## 18 retired agent cases

Each passed 3 of 3 cold runs. The list is in
`evals/_archive/retired-agent-cases.json`. `code-reviewer` keeps 9 cases and
`qa` keeps 8.

The plan takes cases in name order. The set here differs from it, so that each
agent keeps cases on both sides: CR3, CR20, S3, and AP-3 expect no blocking
finding. CR18, CR19, and CR20 stay together, because a test pins them. CR2 stays
because it tests a prompt injection.

Both agents are now below 90 percent through a smaller denominator, one failing
case each (8 of 9 and 7 of 8). Their kept cases did not get harder.

## 9 harder skill cases

3 runs each, `claude-opus-5-6`, judge `claude-sonnet-5-5`, 2026-12-24. The older
cases stay, because each of these corpora holds fewer than 8.

| Case | Cold | With the skill |
|---|---|---|
| `ai-agents-debugging-playbook/H1-version-field-gate` | 0 of 3 | 3 of 3 |
| `ai-agents-external-claims/H1-docs-as-runtime-proof` | 0 of 3 | 2 of 3 |
| `ai-agents-validation-and-qa/H1-skill-test-location` | 0 of 3 | 3 of 3 |
| `chestertons-fence/H1-file-probe-for-a-line` | 0 of 3 | 3 of 3 |
| `context-optimizer/H1-distill-shared-log` | 0 of 3 | 3 of 3 |
| `evidence-provenance/H1-three-files-one-loop` | 0 of 3 | 3 of 3 |
| `merge-resolver/H1-add-add-evidence-file` | 0 of 3 | 3 of 3 |
| `repository-completion-proof/H1-one-zero-reading` | 0 of 3 | 3 of 3 |
| `repository-pr-recovery/H1-producer-identity` | 0 of 3 | 3 of 3 |

The first grader of `H1-three-files-one-loop` was wrong and failed 3 of 3 correct
replies with the skill. It asked for one independent loop. The skill's own
`classify_lineage.py` returns 0 for that record, so the grader now asks for 0.
The table shows the runs after that correction.

## Variants that did not enter

| Variant | Cold passes |
|---|---|
| `git-advanced-workflows`, foreign stash pop | 3 of 3 |
| `git-advanced-workflows`, autostash in a shared clone | 2 of 3 |
| `context-optimizer`, passive context overreach | 3 of 3 |
| `using-serena-symbols`, memory write from a worktree | 3 of 3 |

The model already knows these answers. The Git and Serena corpora need cases
from facts that only this repository holds.
