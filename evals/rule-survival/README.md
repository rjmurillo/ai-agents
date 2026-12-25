# Rule survival

This check finds the rules that an eval corpus cannot protect (issue #8469).

A gate that keeps a cut when the score does not fall trusts the corpus to notice
a bad cut. If no case exercises a rule, the score stays level when the rule is
gone, and the gate lets a good rule go. The check deletes each rule on purpose
and looks for a case that falls.

## Use it before you cut

Run this step before you cite a level score as evidence that a rule or a skill
is safe to cut:

```bash
uv run --frozen python scripts/eval/rule_survival.py check \
    evals/rule-survival/<report>/report.json ship/5-discharge
```

| Exit | Meaning |
|---|---|
| 0 | A case protects every rule you named. A level score is evidence |
| 1 | A rule is not protected, the report does not measure it, or the report is stale. Do not cite the score. Add a case that falls without the rule, or justify the cut some other way |
| 2 | An input cannot be used |

A report is stale when:

- `SKILL.md` or a measured case changed.
- A protective case left the split.
- The split has no case to score.

Run it on the tree before the cut. After the cut the rule is gone, and the check
reports it as stale.

## What counts as a rule

`rule_survival.py list <skill>` prints the rules of a skill:

- `intro-N`: one block before the first level 2 heading. Each numbered always-on
  rule is one block.
- A heading slug, such as `5-discharge`: one heading with its own text.

`skill` names the whole skill in `run --item`, in `check` and in a report. `list`
does not print it.

A deletion also removes each exact copy of the rule's prose lines (40 or more
characters, outside a code fence) from the Markdown files of the skill, because a
control that still holds the rule cannot show its effect. A line that another
rule of `SKILL.md` also holds stays, so a case for that rule does not count here.

## How a rule is scored

1. `baseline` runs the held-out (`sel`) cases with nothing deleted. A case that
   never passes cannot fall, so later passes leave it out.
2. `skill` deletes the whole skill. Later passes also leave out a case that stays
   level without the skill.
3. Each later pass deletes one rule and scores the cases that remain.

The check scores the graders that the rewrite evidence gate counts: deterministic
graders that are not route graders (`probe_subset` in the skillopt skill). Each
pass gets an unchanged copy of the cases and graders. `report` refuses to mix
passes whose copies differ.

| Verdict | Meaning |
|---|---|
| protected | A named case passes less often without the rule (one-sided Fisher exact test, 0.05 shared over the cases) |
| unprotected | No case clearly falls |
| unknown | A case has no score, or it fell and the runs cannot settle it yet. Run it again with `--case`, for the rule and for `baseline`, until both have 6 or more runs |
| not-run | Nobody deleted this rule on this corpus |

A case of the split that the baseline left out counts as unscored: the report
names it, and it takes a share of the 0.05. `report` leaves out a pass with no
complete result, and names it on stderr. Run that pass again.

The verdict is per case and not on the mean. One protective case among ten moves
the mean by 0.1, which is not above the noise floor of the mechanism probe.

One screening run per rule is enough to start. When a case depends on a rule, the
case fails that run. When a run misses the fall by chance, the report calls the
rule unprotected, which is the safe side.

## Run it

`--dry-run` prints the cases and the run count and spends nothing.

```bash
R="uv run --frozen python scripts/eval/rule_survival.py"
S="--model claude-opus-5-6 --out $HOME/scratch/s1 --max-cost-usd 15"
$R run --skill ship --item baseline --runs 6 $S
$R run --skill ship --item skill --runs 3 $S
$R run --skill ship --item 5-discharge --runs 1 $S
$R run --skill ship --item 5-discharge --runs 5 --case <case that fell> $S
$R report $HOME/scratch/s1 --out evals/rule-survival/<date>-<model>
```

Each pass adds its cost to `ledger.jsonl`.

## First report

[2026-12-25, claude-opus-5-6](2026-12-25-claude-opus-5-6/report.md), held-out
split:

| Corpus | Rules (2026-12-25) | Protected | Cases that need the skill |
|---|---|---|---|
| ship | 34 | `5-discharge`, `6-report` | 4 of 10 |
| autoplan | 29 | `phase-4-final-gate` | 3 of 9 |
| build | 37 | `gate-failure-disposition` | 1 of 13 |

The control is `build/handoff`, a good rule whose only case is in the `train`
split. It is unprotected on `sel` (`check` exits 1) and protected on `train`
(`check` exits 0).

How far to trust it:

- 93 of the 96 unprotected verdicts (2026-12-25) rest on one screening run per
  case. The other 3 fell once and did not fall clearly in 5 more runs.
- 42 of the 100 rules (2026-12-25) are `intro-N` blocks, mostly the always-on
  preamble. Other skills in the plugin hold the same text. A run does not load
  them, but it could read them.
- The passes cost $115.89 (2026-12-25), about $1.16 per rule. A case that passes
  without the whole skill is never run per rule, and that keeps the cost down.

## Limits

- A reworded copy of a rule, or a copy outside the skill directory, stays in
  place, so a rule can read as unprotected because its copy still works.
- A code fence with a blank line before the first level 2 heading splits into two
  rules. No shipped `SKILL.md` had one on 2026-12-25.
- `unprotected` does not mean the rule is useless. It means this corpus cannot
  tell.
- The check assumes that a case that passes without the whole skill also passes
  without one rule of it.
- A report holds for one model and one version of the skill and its cases. Any
  edit to `SKILL.md` makes `check` report it as stale. An edit to another file of
  the skill prints a note only.
- `check` does not see a change elsewhere in the plugin. The report records the
  measured plugin as `plugin_sha256`.
- A confirming run repeats a case because it fell, and the first fall counts, so
  the test leans a little toward `protected`. Confirm with 5 or more runs.
