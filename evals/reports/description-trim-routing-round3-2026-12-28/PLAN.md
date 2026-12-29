# Round 3 routing evaluation plan, 2026-12-28

Issue #8341, ADR-131 (shorten batch, per-skill gate G4). This plan was written
and committed before the first scored run. A failing skill reverts to its `main`
text. There is no second wording and no rerun to change a result.

## Candidate and base

- Before arm: the 82 skill descriptions of `.claude/skills` on `origin/main` at `7ba2fd794` (2026-12-28).
- After arm: the same 82 skills at `f6761cca2` (2026-12-28). Eight descriptions differ and are 379 characters shorter in total.
- `arms.json` holds both arms. `changed.json` names the eight skills.

## Query corpus

`queries.json` holds 36 frozen rows from `../description-trim-routing-round2-2026-12-10/queries.json`.

- 32 rows aim at a changed skill: for each skill one `verbatim`, one `close`, one `paraphrase` and one held-out row. The row with the smallest sha256 of its id wins.
- 4 `close` rows aim at skills whose pointer or neighbor text changed: `ai-agents-research-methodology`, `memory`, `review`, `skill-bootstrap`.

The held-out rows were unseen in round 2. They are not unseen now, because they are committed text. They gate like every other row.

## Runs

| Cell | Listing cap | Model | Rows |
|---|---|---|---|
| `lifted-claude-sonnet-5-6` | 80,000 | `claude-sonnet-5-6` | 72 |
| `lifted-claude-opus-5-6` | 80,000 | `claude-opus-5-6` | 72 |
| `default-claude-sonnet-5-6` | host default | `claude-sonnet-5-6` | 72 |

The default-cap Opus cell is left out to stay under the cost limit. One run per row and arm, 2 workers, through the hub (`CLAUDE_CONFIG_DIR=$HOME/.claude-hub`), at the CLI's default effort. A row that another model served is an error and reruns.

```bash
CLAUDE_CONFIG_DIR=$HOME/.claude-hub uv run python evals/skill-description-routing/route_cli.py \
  --arms R/arms.json --queries R/queries.json --out R/<cell>.jsonl \
  --models <model> --workers 2 [--char-budget 80000]
```

Estimate: about 0.03 USD per Sonnet 5.6 row and 0.06 USD per Opus 5.6 row at list price, so about 8.60 USD for 216 rows. The limit is 10 USD.

## Per-skill pass rule

Pool the scored pairs of the three cells. For each changed skill, N is the number of pairs that aim at it, and `k = floor(N / 12)`.

- Own gate: `correct after >= correct before - k`.
- Intrusion gate: rows that aim at another skill but route to this one, `after <= before + k`.
- `N = 0` fails.

`per_skill_gate.py` applies the rule with the round 2 functions.

## Limits

With N = 12 the gate catches a broken description, not a small change in rate. Copilot CLI routing is not measured: the harness drives Claude Code only.
