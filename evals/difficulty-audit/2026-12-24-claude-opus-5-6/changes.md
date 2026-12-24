# What this audit changed

`before/report.md` scores the cases at c08efeca6d (2026-12-24). `report.md`
scores them after the changes below. Five cases that merged to `main` during
the work are in the second report only.

## 18 retired agent cases

Each passed 3 of 3 cold runs. The list is in
`evals/_archive/retired-agent-cases.json`. `code-reviewer` and `qa` keep at
least 8 cases each.

The plan takes cases in name order. The set here differs from it, so that each
agent keeps cases on both sides: CR3, CR20, S3, and AP-3 expect no blocking
finding. CR18, CR19, and CR20 stay together, because a test pins them. CR2 stays
because it tests a prompt injection.

`code-reviewer` is below 90 percent (8 of 9) through a smaller denominator only.
Its kept cases did not get harder. `qa` also got a harder case (7 of 9).

## 19 harder cases

3 runs each, `claude-opus-5-6`, judge `claude-sonnet-5-5`, 2026-12-24. The older
cases stay, because these corpora hold fewer than 8 or hold guard cases.

A case enters only when it fails cold, so these cases lower the first-try rate by
construction. The second column is the real test: the skill or agent must pass.

| Case | Cold | With the skill or agent |
|---|---|---|
| `agents/qa/verdict-AP-8` | 0 of 3 | 3 of 3 |
| `agents/security/verdict-S6` | 0 of 3 | 3 of 3 |
| `agents/security/verdict-S8` | 0 of 3 | 3 of 3 |
| `agents/silent-failure-hunter/verdict-SFH8` | 0 of 3 | 3 of 3 |
| `agents/silent-failure-hunter/verdict-SFH9` | 0 of 3 | 3 of 3 |
| `ai-agents-debugging-playbook/H1-version-field-gate` | 0 of 3 | 3 of 3 |
| `ai-agents-external-claims/H1-docs-as-runtime-proof` | 0 of 3 | 2 of 3 |
| `ai-agents-validation-and-qa/H1-skill-test-location` | 0 of 3 | 3 of 3 |
| `chaos-experiment/H1-tolerance-verdict` | 1 of 3 | 3 of 3 |
| `chestertons-fence/H1-file-probe-for-a-line` | 0 of 3 | 3 of 3 |
| `context-optimizer/H1-distill-shared-log` | 0 of 3 | 3 of 3 |
| `domain-design/H1-evaluate-reconstructed-fetch` | 0 of 3 | 3 of 3 |
| `evidence-provenance/H1-three-files-one-loop` | 0 of 3 | 3 of 3 |
| `git-advanced-workflows/H1-publish-from-stale-checkout` | 0 of 3 | 2 of 3 |
| `merge-resolver/H1-add-add-evidence-file` | 0 of 3 | 3 of 3 |
| `pre-mortem/H1-score-bands` | 0 of 3 | 2 of 3 |
| `repository-completion-proof/H1-one-zero-reading` | 0 of 3 | 3 of 3 |
| `repository-pr-recovery/H1-producer-identity` | 0 of 3 | 3 of 3 |
| `using-serena-symbols/H1-no-active-project` | 0 of 3 | 3 of 3 |

Two graders were wrong at first. The table shows the runs after each correction.

The first grader of `H1-three-files-one-loop` was wrong and failed 3 of 3 correct
replies with the skill. It asked for one independent loop. The skill's own
`classify_lineage.py` returns 0 for that record, so the grader now asks for 0.

The first grader of `H1-publish-from-stale-checkout` was too strict. It compared
a merged file byte for byte and asked for the literal word "stop".

## The hill climb

| Iteration | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Cases accepted | 4 | 3 | 1 | 1 | 1 | 2 | 2 | 1 | 1 | 1 | 2 | 0 | 0 |

It stopped after two iterations in a row added nothing.

## Variants that did not enter

| Variant | Cold passes |
|---|---|
| `git-advanced-workflows`, foreign stash pop | 3 of 3 |
| `git-advanced-workflows`, autostash in a shared clone | 2 of 3 |
| `context-optimizer`, passive context overreach | 3 of 3 |
| `using-serena-symbols`, memory write from a worktree | 3 of 3 |
| `chaos-experiment`, cache corruption that validators pass | 3 of 3 |
| `pre-mortem`, prevention-only inventory | 3 of 3 |
| `security` S7 | 3 of 3 |
| `silent-failure-hunter` SFH4, SFH5, SFH6, SFH7 | 3 of 3 each |
| `qa` AP-7 | 3 of 3 |
| `code-reviewer` CR21 to CR26, CR28 | 3 of 3 each |
| `code-reviewer` CR27 | 2 of 3 |

The model already knows most of these answers. Rules that rate a small harm as
severe, or that exist only in this repository, made the cases that held.

`CR27` also failed 3 of 3 runs with the agent. The staged agent run does not carry
the review contract (`technical-review.md`), and the replies say so. The agent then
uses its short fallback rules. Until the stage carries that file, a
`code-reviewer` case cannot test the contract.
