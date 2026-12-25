# What this audit changed

`before/report.md` scores the cases at c08efeca6d (2026-12-24). `report.md`
scores them after the changes below. Nine cases that merged to `main` during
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

## 20 harder cases

3 runs each, `claude-opus-5-6`, judge `claude-sonnet-5-5`, 2026-12-24. The two
`git-advanced-workflows` cases ran on 2026-12-25, with issue #8482. The older
skill cases stay, because each of these corpora holds fewer than 8. Security
cases never retire, whatever their number. `qa` lost seven older cases above.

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
| `domain-design/H1-three-design-axes` | 0 of 3 | 3 of 3 |
| `evidence-provenance/H1-three-files-one-loop` | 0 of 3 | 3 of 3 |
| `git-advanced-workflows/H2-lost-work-date-sort` | 1 of 3 | 3 of 3 |
| `git-advanced-workflows/H2-stale-name-match` | 0 of 3 | 3 of 3 |
| `merge-resolver/H1-add-add-evidence-file` | 0 of 3 | 3 of 3 |
| `pre-mortem/H1-score-bands` | 0 of 3 | 2 of 3 |
| `repository-completion-proof/H1-one-zero-reading` | 0 of 3 | 3 of 3 |
| `repository-pr-recovery/H1-producer-identity` | 0 of 3 | 3 of 3 |
| `using-serena-symbols/H1-no-active-project` | 0 of 3 | 3 of 3 |

Two cases were wrong at first. The table shows the runs after each correction.

The first grader of `H1-three-files-one-loop` was wrong and failed 3 of 3 correct
replies with the skill. It asked for one independent loop. The skill's own
`classify_lineage.py` returns 0 for that record, so the grader now asks for 0.

The first prompt of the `domain-design` case omitted two required fields, so the
literal answer was exit 2. The first grader of the corrected case then failed two
correct replies, because they also said what another input would change.

## The hill climb

| Iteration | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Cases accepted | 4 | 3 | 1 | 1 | 1 | 2 | 2 | 1 | 1 | 1 | 2 | 0 | 0 |

It stopped after two iterations in a row added nothing. Then a review found two
bad cases. The `domain-design` case came back after a correction. The Git case from
iteration 7 did not, so 18 of the 19 stay.

## The Git corpus, issue #8482

`git-advanced-workflows` was the last corpus above 90 percent: 3 of 3 cold at
b64f0e80bb (2026-12-24). It is now 3 of 5 with two new cases, and no corpus is
above the line. The three older cases did not get harder.

Both cases come from the memory `agent-workflow/fleet-worktree-live-versus-abandoned`,
which records one incident and two measurements:

- `H2-stale-name-match`: a worktree with no write for 263 minutes had the name of a
  running agent plus a number, and work on the review threads froze again. All three
  cold replies call it live because of the name.
- `H2-lost-work-date-sort`: one stale worktree reported 56 commits ahead, and most of
  its files matched `main`. Two of three cold replies sort by that count.

The graders took three corrections, and each one came with a new case name and new
runs. The first prompt did not say that the repository squash-merges, so a sort by
count was arguable. The next grader asked for an anchor on a tip that a named branch
already holds, and it failed a correct cold reply. Then a review found that a correct
reply could fail for a missing reason or for no mention of the name. The last two
corrections only accept more replies.

The `live or abandoned worktree` variant below failed for two reasons. Its prompt
did not name a procedure, so "treat it as live" was a fair answer. The judge also
failed two replies with the skill that met the written rationale.

## 7 cases left out of both reports

They build a repository with a scaffold script and need granted tools. A cold run
has neither, so its failure says nothing about difficulty. `report.md` names them.

## Variants that did not enter

| Variant | Cold passes |
|---|---|
| `git-advanced-workflows`, foreign stash pop | 3 of 3 |
| `git-advanced-workflows`, autostash in a shared clone | 2 of 3 |
| `git-advanced-workflows`, publish two files from a stale checkout | 2 of 3, and 1 of 3 with the skill |
| `git-advanced-workflows`, tools in a moved worktree | 0 of 3, but the grader was wrong |
| `git-advanced-workflows`, live or abandoned worktree | 0 of 3, and 0 of 3 with the skill |
| `git-advanced-workflows`, fleet join order | 0 of 3, but the prompt left out the squash merge |
| `git-advanced-workflows`, squash fleet order | 0 of 3, but the grader was wrong |
| `git-advanced-workflows`, lost work sort key | 1 of 3, but the grader was too strict |
| `git-advanced-workflows`, name collision triage | 0 of 3, but the grader was too strict |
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

The moved worktree case expected `--extra dev` in the repair command, as the skill
says. That is out of date: a plain `uv sync` installs the `dev` group, so the cold
replies were correct.

`CR27` also failed 3 of 3 runs with the agent. The stage holds the review contract
(`skills/review/resources/technical-review.md`), but the agent did not find it. It
searched its working directory, and the plugin root is elsewhere. The agent then
used its short fallback rules. Until that lookup works, a `code-reviewer` case
cannot test the contract.
