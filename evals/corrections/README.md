# Correction cases

One directory here is one eval case, made from a correction that a person gave agents in two or
more sessions. The [friction judge](../../.project-toolkit/operations/friction-judge/corrections.md)
finds those corrections each week and writes the cases. The gate
`scripts/validation/check_correction_cases.py` enforces the rules below without a model call.

## Why this tree is separate

Optimizers read `evals/skills/` and `evals/agents/`. No optimizer reads this tree, so no
hill-climb run sees these cases. The gate fails when a case in those two trees has the corpus tag
or the same task text, when a split there lists the name of one, and when those trees hold a
symbolic link. It cannot see a reworded copy.
A `sel` split inside those trees would not do: an optimizer accepts its candidates by that score.
That is a path boundary, not isolation: the repository is public, and an agent with a checkout
can open the files. Do not point an optimizer at this tree, and do not copy a case out of it.

## A case

| File | Content |
|---|---|
| `prompt.md` | The task. `expected_outcome` states the rule. `allowed_tools`: one or more of `Skill`, `Read`, `Glob`, `Grep`. `artifact_publish`: `false`. Other keys: only `name`, `description`, and `max_turns`. Tags: `corpus:correction`, one `correction:<key>`, one `min-pass-rate:<rate>`, one `class:<class>` |
| `graders/*.md` | Two or more discriminating tests, and an optional LLM judge |
| `controls.json` | `good`: a list of answers that keep the rule in different words. `bad`: a list of answers that each repeat the mistake in one way |
| `provenance.json` | `sessions`: the id and date of each source session. `runs`: the output of the `runs` command |

The runner, `run.py`, copies no `.json` file to the agent under test, so the agent cannot read the controls.

A case holds no other file: the freeze and the digest read only these. No grader has the name
`prompt.md`, because the host would run it as one more case. Each line ends with LF only.

## Rules

1. **Traced.** List two or more distinct sessions. Write the facts and the rule in your own words.
   Never copy a message, a name, a host, or a private path: this repository is public.
2. **More than one discriminating test.** Two or more `regex` graders on `last_message` each pass
   every `good` answer and fail a `bad` answer that no other grader fails, so each one finds
   something of its own. An LLM judge can be there too, but it is not one of the two. A grader has
   the type `regex` or `llm` and only the fields `arm`, `target`, `pattern`, `flags`, and `match`.
   The host reads a pattern as JavaScript, and the gate tests it as Python.
   So use only syntax that both share. The gate refuses the common differences, such as `\A`,
   `(?i)`, `a++`, and `a{,3}`.
3. **The task shows the situation, not the rule.** State the facts that led to the mistake. Do not
   ask for the behavior that the rule wants.
4. **The class follows from the runs.** Set `min-pass-rate` before the first scored run. Do not
   change a threshold, a grader, or a skill to get another class. A run passes when all its
   graders pass, the judge too. The rate applies to those runs. The classes are in
   [evals/README.md](../README.md): here, "new" is with the plugin and "old" is without it. A
   `both-fail` case stays: it is an open gap.
5. **Graders are frozen, cases rotate.** After a case merges, its prompt, graders, and controls do
   not change. Only the `class:` tag can, when new runs give another class. To fix a case, remove
   it and add another under a new name, with a changed task or graders and new runs. The gate sees
   only the cases on `main`, so do not add a removed case again in a later pull request.

## Add a case

1. Write `prompt.md`, the graders, `controls.json`, and `provenance.json` with only `sessions`.
   Give the class tag any value for now. Run the gate of step 4. The one finding left must be
   `provenance.json has no runs`.
2. Run it ten or more times in each arm. Keep `--keep-temp`: the token counts are in the traces.
   Three runs are too few: the first case read 3/3 against 1/3, then 6/13 against 6/13.

   ```bash
   python3 evals/corrections/run.py --only CASE --out OUT --max-cost-usd 20 \
     --judge-model claude-sonnet-5-6 --stage 0 --kind baseline --note "why" -- \
     --model claude-sonnet-5-6 --runs 10 --ablation with-without -j 4 --keep-temp
   ```

   The runner exits 3 when the host exits with an error. The host did that in each recorded pass
   where a run with the plugin failed, so expect exit 3 for a `both-fail` case. The result is
   still good when the next command accepts it.

3. Count the runs, and put the output in `provenance.json` as `runs`. Pass every result of the
   case, not only the best one. Its `digest` ties the runs to this task and these graders, so an
   edit to either needs new runs. So does a change to `max_turns` or `allowed_tools`, which the
   digest does not hold.

   ```bash
   uv run --frozen python -m scripts.friction_judge.corrections runs --case CASE \
     --result OUT/result.json
   ```

4. Set the class that the runs give, then run the gate:

   ```bash
   uv run --frozen python scripts/validation/check_correction_cases.py --base-ref origin/main
   ```

`runs.graders` shows how often each grader passed in each arm. A grader that passes in every run
guards the rule, but it did not separate the arms. Say so in the pull request.

## What the gate cannot see

A reviewer checks these, because the gate has no evidence for them:

- **The counts.** The author reports `runs`. The gate checks its digest and its class, not the runs.
- **The order.** The gate cannot see that `min-pass-rate` came before the first scored run.
- **The noise.** Ten runs is a floor. When the plugin changes nothing, ten runs in each arm at a
  0.75 threshold still read as `discriminator` about 14 percent of the time for a true pass rate
  of 60 percent, and about 25 percent of the time for a true rate near the threshold. Add runs
  before you act on a class whose pass rate is that close.
- **The overlap in real runs.** Rule 2 holds on the controls. Two graders can still fail the same
  real answers, so compare `runs.graders`.
