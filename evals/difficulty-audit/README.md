# Difficulty audit

This audit finds eval corpora that the best current model passes without help
(issue #8334). A case like that cannot show that a skill or agent works, and it
cannot rank two versions of one.

## How a case is scored

Each active case under `evals/skills/` and `evals/agents/` runs cold. The model
gets the case prompt and an empty plugin: no skill, no agent, no repository
rule. The case's own graders score the reply.

| Term | Meaning |
|---|---|
| Corpus | One case directory, such as `skills/github` |
| First try | The earliest cold run of a case that got a score. An error is not a try |
| First-try rate | Cases whose first try passed, over cases that have one |
| No score | Every run errored, or the host skipped the paid graders. Counted apart, never as a failure |
| Saturated | First-try rate above 90 percent |

A case that passes with its skill and fails cold is doing its job. That is why
the audit does not measure the pass rate with the skill loaded.

Some skill cases check that the `Skill` tool was called. Such a case always
fails cold, so the audit does not see it as saturated even when its other
graders pass.

## What happens to a saturated corpus

The report plans each case of such a corpus that passed on the first try.

| Action | When |
|---|---|
| keep | A repeat cold run failed, or the case is a guard, a negative control that a model alone passes by design (`forbid-route:` or `gate:skip-rule-not-applicable` tag) |
| harden | Fewer than 3 cold runs, or it is a security case (the security tier, or `PROTECTED_CASES` in `convert_agent_scenarios.py`), or it is the only case for its gate, or the corpus would drop below 8 cases (the least the rewrite evidence gate accepts). Add a harder variant from a real failure, or a negative control |
| retire | Passed 3 of 3 cold runs, and no limit above applies |

The plan is advice for a reviewer. The script does not edit or delete a case.
Agent verdict cases carry no guard tag, so the reviewer keeps at least one case
per agent whose expected verdict accepts, and every case that a test names.

A harder variant counts only when it fails cold and passes with its skill
loaded, over 3 runs each (2 of 3 decides, ADR-057). Check that with
`evals/skills/run.py --only <skill>/<case> ... -- --ablation with-without --runs 3`.
A variant that passes cold does not enter the corpus. Record both numbers, and
why each case retired, in `changes.md` beside the report.

A retired agent case leaves `evals/agents/` through a row in
`evals/_archive/retired-agent-cases.json` and a `git rm` of its directory. Its source row stays, so to restore
it, delete the row and run `scripts/eval/convert_agent_scenarios.py`.

## Run it

`run` spends model calls. `report` spends none. Use an `--out` directory
outside the repository, because the host refuses a plugin root inside a clone
that has many worktrees.

```bash
A=~/src/scratch/difficulty-audit
python3 scripts/eval/difficulty_audit.py run --model <id> --out $A/first --max-cost-usd 130 --dry-run
python3 scripts/eval/difficulty_audit.py run --model <id> --out $A/first --max-cost-usd 130
python3 scripts/eval/difficulty_audit.py report $A/first --out $A/report

# Two more cold runs for the cases that could retire
python3 scripts/eval/difficulty_audit.py run --model <id> --out $A/confirm --runs 2 \
    --confirm $A/report/report.json --max-cost-usd 40

python3 scripts/eval/difficulty_audit.py report $A/first $A/confirm \
    --out evals/difficulty-audit/<date>-<id> \
    --previous evals/difficulty-audit/<last>/report.json --file-issue
```

Do not mix runs from before and after an edit of a case. The report finds a
case by its name, so an old pass would count for the new text. Give an edited
case a new name, or leave its old runs out.

`--file-issue` files one issue, labeled `eval-difficulty-audit`, that lists the
corpora that crossed the line since `--previous`. Without `--previous`, every
saturated corpus counts as crossed. A model gets one issue at most. An
incomplete audit files none.

`ledger.jsonl` records the cost of each pass. It is separate from
`evals/skills/ledger.jsonl`, so audit spend does not mix with skill evidence.

The audit leaves out each case with a `case.yaml`. Such a case builds a
repository with a scaffold script and needs granted tools. A cold run has
neither, so its failure would say nothing about difficulty. The report names
these cases.

## When to repeat it

Repeat it when a new model becomes the best one. The daily
`Model Release Benchmarks` workflow files one issue per new model, and that
issue carries the audit command. CI does not run the audit. Like every eval, it
is a subscription run that an agent starts by hand or in a T3 thread (see "Eval
runs are subscription runs" in `evals/README.md`).
