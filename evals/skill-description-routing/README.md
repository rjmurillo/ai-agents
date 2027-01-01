# Skill description routing eval

This eval asks one question. Does a shorter skill `description:` still route a request to the same skill?

It compares two catalogs on the same queries, through the real Claude Code CLI.

1. **before**: the frontmatter of every skill at the base commit.
2. **after**: the frontmatter of every skill in the candidate tree.

## Method

Each run starts `claude --print` in a fresh workspace. The workspace holds every skill as a stub.
A stub keeps the real frontmatter of one arm and a one-line body. `Skill` is the only tool.
The arms differ only in frontmatter, so a routing change comes from the description.

The record keeps the first skill the model invoked. Each run gets one outcome:

| Outcome | Meaning |
|---|---|
| `correct` | The first `Skill` call names the target skill |
| `wrong` | The first `Skill` call names another skill |
| `none` | The model made no `Skill` call |

## Queries

`queries.json` holds 356 queries over 81 skills (2026-12-31). Each query names its target skill and a kind.

| Kind | Count | Source |
|---|---|---|
| `verbatim` | 98 | The first trigger phrase quoted in the `before` description, extracted by script |
| `close` | 119 | Written by a separate agent that saw only `before` descriptions |
| `paraphrase` | 126 | Written by the same agent as a reworded request |
| `boundary` | 13 | 2 added for issue #7943, and 11 from the [2026-12-31 close questions](../reports/skill-boundary-questions-2026-12-31.md). Each probes one routing boundary that the other kinds do not test |

The 2026-11-26 report scored 340 queries. The two `negotiation` queries (`close`, `paraphrase`) were removed when the skill left the toolkit. `score.py` reads `queries.json`, so rescoring the committed results against it (2026-12-03, `c81c7c340` plus the two `boundary` rows) scored 329 pairs per model and reported 11 rows as `missing`: 9 query ids that skill folds had renamed, and the 2 `boundary` rows, which postdate the results. Later folds renamed more ids, and on main at `2d3436367e` (2026-12-18) the same rescore reports 90 rows as `missing`. The `push-pr` retirement (#7587) renames 3 more to `ship:push-pr-*` and sends them to `ship`. On this branch (2026-12-18) the rescore matches 254 of 347 queries per model and reports 93 rows as `missing`.

The query author never saw the candidate text. That keeps the queries from favoring the `after` arm.
The `boundary` rows are the exception: their author also wrote the description change they test, so they can favor the `after` arm.

The `verbatim` kind favors the `before` arm by design, since it quotes that arm.

| Boundary row | Expected skill | What it checks |
|---|---|---|
| `github:verdict-only` | `github` | A merge verdict with no thread work stays out of `pr`, which works threads and can push fixes |
| `retrospective:systemic-correction` | `retrospective` | A correction that shows a repeated, systemic failure goes to a retro, not to `reflect` |
| `skillforge:no-eval-set` | `skillforge` | Improving a skill with no scored eval set stays out of `skillopt`, which stops without one |
| `ai-agents-debugging-playbook:hook-miss` | `ai-agents-debugging-playbook` | A hook that let an error through is a gate failure, not a code bug for `debug` |
| `ai-agents-failure-archaeology:seen-before` | `ai-agents-failure-archaeology` | A past failure goes to the settled incidents, not to `memory-search` |
| `memory:save-to-serena` | `memory` | Saving a memory stays out of `ai-agents-docs-of-record` |
| `receipts:did-you-run-it` | `receipts` | Doubt about the last reply stays out of `evidence-provenance` |
| `receipts:fixed-or-resolved` | `receipts` | Doubt about claimed review fixes stays out of `pr` and `github` |
| `stuck-detection:going-in-circles` | `stuck-detection` | A live loop stays out of `observability`, which reads past logs |
| `decision-critic:poke-holes` | `decision-critic` | Testing a plan's reasoning stays out of `pre-mortem` |
| `prompt-engineer:tighten` | `prompt-engineer` | Rewording a prompt stays out of `context-optimizer` |
| `technical-writing:still-right` | `technical-writing` | Checking prose docs stays out of `sync`, which reads specs |
| `pr:merge-on-green` | `pr` | Merging after a wait for checks stays out of `github` |

## Files

| File | Role |
|---|---|
| `extract_arms.py` | Reads both trees and writes `arms.json`, `changed.json` and `before-descriptions.json` |
| `route_cli.py` | Runs every query in every arm and appends one row per run to a JSONL file |
| `score.py` | Scores one or more result files against gates G1 to G4 |
| `triage_eval.py` | Runs SkillForge keyword triage on the queries and prints the action counts (issue #7800) |
| `triage_negatives.json` | 70 requests no skill covers, the negative control for `triage_eval.py` |
| `queries.json` | The queries above |
| `changed.json` | The skills whose description differs from the base and ships in the change |
| `results/` | One JSONL file per model for the deciding run |

`arms.json` is not committed. `extract_arms.py` rebuilds it from the two trees.

## Run it

Run from a checkout that holds `scripts/eval`. Keep to two workers on a shared subscription.

```bash
uv run python evals/skill-description-routing/extract_arms.py <candidate-worktree> <out-dir> <before-ref>
cp evals/skill-description-routing/queries.json <out-dir>/
uv run python evals/skill-description-routing/route_cli.py \
    --arms <out-dir>/arms.json --queries <out-dir>/queries.json \
    --out <out-dir>/results-sonnet.jsonl --models claude-sonnet-5-5 --workers 2 --char-budget 80000
uv run python evals/skill-description-routing/route_cli.py \
    --arms <out-dir>/arms.json --queries <out-dir>/queries.json \
    --out <out-dir>/results-opus.jsonl --models claude-opus-5-5 --workers 2 --char-budget 80000
python3 evals/skill-description-routing/score.py <out-dir> <out-dir>/results-sonnet.jsonl <out-dir>/results-opus.jsonl
```

`score.py` reads `queries.json` and `changed.json` from `<out-dir>`. The extractor writes only `changed.json`, so copy the queries in.
Run the models one at a time. Two runs at once double the worker count.

A run resumes. A row already in the output file is skipped unless it errored.

## Keyword triage

SkillForge keyword triage is a second reader of skill descriptions. `triage_eval.py` builds an index over one checkout's `.claude/skills` with that checkout's `discover_skills.py`, then runs its `triage_request` on each query. HOME points at a temporary directory, so no user cache or plugin root changes the count. It calls no model and takes about 20 seconds.

```bash
python3 -I evals/skill-description-routing/triage_eval.py
python3 -I evals/skill-description-routing/triage_eval.py --queries evals/skill-description-routing/triage_negatives.json
python3 -I evals/skill-description-routing/triage_eval.py --tree <other-checkout> --rows <out.jsonl>
```

It prints the count of each action, how often the expected skill is the first recommended skill (`expected_first`) or any recommended skill (`expected_any`), how many CLARIFY answers came from the trigger sections (`trigger_clarify`) and how many of those list the expected skill first, and the indexed skill count. `CREATE_NEW` on `queries.json` should stay low. `CREATE_NEW` on `triage_negatives.json` should stay high, and `trigger_clarify` there should stay 0: those requests name topics no skill covers, so a change that only stops creating skills fails there.

`triage_negatives.json` holds three kinds of request. `negative-product` (30) names products no skill mentions. `negative-plain` (20) uses common words and helped pick the three-term rule in `trigger_covering_skills`. `negative-plain-heldout` (20) was written in the same session, before that choice, and was not used to tune it. Git history cannot show that order: all 40 plain rows landed in one commit.

## Description visibility observer

`observe_listing.py` runs one cheap Claude Code turn per arm and cap with session persistence on, then parses the initial `skill_listing` attachment in the temporary transcript. It writes `listing-visibility.json`, which maps every listed skill to `true` when its entry carried a description and `false` when the entry carried only the name. Use it for the shown-versus-name-only report split. It does not replace a routing row and does not change the gates.

```bash
uv run python evals/skill-description-routing/observe_listing.py \
  --arms evals/reports/description-trim-routing-2026-12-09/arms.json \
  --out evals/reports/description-trim-routing-2026-12-09/listing-visibility.json
```

`split_visibility.py` joins that map with scored result pairs. It writes one block per model and cap, with correct rates for description, name-only, and missing target entries.

```bash
uv run python evals/skill-description-routing/split_visibility.py \
  --queries evals/reports/description-trim-routing-2026-12-09/queries.json \
  --visibility evals/reports/description-trim-routing-2026-12-09/listing-visibility.json \
  --out evals/reports/description-trim-routing-2026-12-09/visibility-split.json \
  evals/reports/description-trim-routing-2026-12-09/default-claude-opus-5-5.jsonl \
  evals/reports/description-trim-routing-2026-12-09/default-claude-sonnet-5-5.jsonl \
  evals/reports/description-trim-routing-2026-12-09/lifted-claude-opus-5-5.jsonl \
  evals/reports/description-trim-routing-2026-12-09/lifted-claude-sonnet-5-5.jsonl
```

## The serving model

A gateway can answer a request with a model other than the one asked for. Such a run says nothing about the model under test.

Every row records `served`, the models the API responses named, and `session`, the CLI session id.
A run is an `error` row when `served` is not exactly the requested model. That covers a run another model served, a run two models served, and a run that named no model.
An error row reruns on the next invocation and never reaches the score.
A message Claude Code wrote itself, such as an API error, names the model `<synthetic>`. It does not count as a serving model.
A row with no `served` field predates this check. It reruns when you resume its result file. `score.py` still reads it and reports it as `not recorded`.

Pass `--models` the full model id, as the API names it. The check is an exact match, so an alias makes every run an error.

`served` is what the stream reports. To confirm it, look the `session` ids up in the gateway's own request log.

`score.py` prints a `run` block per model: the row count, the `served` values, the `char_budget` values, token totals and run seconds.
Run seconds sum the whole of each run: the sandbox setup and the CLI process.
`route_cli.py` prints the wall seconds of each invocation. Record these with every result.

## The listing cap

Claude Code caps the skill listing it sends to the model. Past the cap it drops descriptions and keeps names.
`--char-budget` sets `SLASH_COMMAND_TOOL_CHAR_BUDGET` for the run.
In the 2026-11-26 run, a value of 80000 showed all 121 descriptions in both arms.

Without it, the arms show different numbers of descriptions. A score then mixes three groups of skills.
Some show in both arms, some only in `after`, and some in neither.
A skill shown in neither arm passes without its description being read, so a capped run proves nothing about that skill.

Every row records `listed`, the number of catalog entries the CLI reported. It must be constant across a run.

## Gates

The gates were written down before any routing score was read. They sat in a session note, not in a commit.
The report under `evals/reports/` states them again with the results.

| Gate | Scope | Passes when |
|---|---|---|
| G1 | Per model | `after` correct rate minus `before` correct rate is -0.03 or better |
| G2 | Per model | `after` wrong rate minus `before` wrong rate is +0.03 or lower |
| G3 | Per model | `before` does not win the discordant pairs at p < 0.05, two-tailed sign test |
| G4 | Per skill | Summed over both models, `after` is correct on at most 1 fewer run than `before` |

`score.py` decides G1 and G2 on outcome counts, so a change that lands exactly on the margin passes.

These gates are this eval's own standard. They are not the ADR-057 acceptance gate.
That gate allows no score drop and counts only scenarios that pass every base run.
This eval ran each query once per arm, so it cannot show a stable baseline.

A skill that fails G4 keeps its base description. If G4 reverts any skill, the final catalog reruns on one model.
That rerun must pass G1 and G2.

An errored run reruns once. A pair that still has an error is dropped and counted in the report.
A skill with no scored query does not ship a changed description.

## Limits

- One run per query per arm per model. A single run cannot separate a real change from run noise.
- The stub body removes the skill text, so this measures routing only, never skill behavior.
- The gates test for harm. A pass means no harm was detected at this sample size.
- Queries were written from the `before` descriptions, so they may miss requests those descriptions never named.
