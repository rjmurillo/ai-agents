# One-shot-vs-shipped benchmark (#2788)

Grades whether the harness produces a same-or-better fix than what humans merged
and shipped, on real closed bugs. The closed loop on a self-graded harness is
broken because the ground truth here is a human-merged, released fix.

## How it runs

```bash
# Validate fixtures and print the call plan with ZERO API spend:
uv run python scripts/eval/eval-oneshot-vs-shipped.py --dry-run

# Live run on the default claude-api cell (reads ANTHROPIC_API_KEY; two model calls per fixture):
uv run python scripts/eval/eval-oneshot-vs-shipped.py --hardest-n 5 --report evals/oneshot-vs-shipped/reports/run.json

# The same run works with no API key on the claude CLI login:
EVAL_PROVIDER=claude-subscription uv run python scripts/eval/eval-oneshot-vs-shipped.py --hardest-n 5 --report evals/oneshot-vs-shipped/reports/run.json
```

For each fixture the harness:

1. Shows the agent the issue and its discourse, withholding the merged fix, and
   asks for a root cause, a fix, and self-set acceptance criteria.
2. Shows an LLM judge the discourse, the shipped fix, the agent's proposal, and
   the discourse-named edges, and asks for a `FULL` / `PARTIAL` / `NONE` grade
   plus which edges the agent fix caught or missed.
3. Aggregates the grade distribution, the same-or-better rate, and the
   edge-catch rate. `PARTIAL` / `NONE` rows feed prompt tuning.

## Fixture schema

One JSON object per file under `corpus/`. This corpus intentionally does not
live under `evals/**/fixtures/`, which is reserved for the shared
agent-vs-baseline fixture schema.

| Field | Required | Meaning |
|-------|----------|---------|
| `id` | yes | Stable fixture id. |
| `source_repo` | yes | `owner/repo` the bug came from. |
| `issue_number` | yes | Issue number in `source_repo`. |
| `title` | yes | Issue title. |
| `discourse` | yes | Issue + discussion text the agent sees. The merged fix is NOT in here. |
| `shipped_fix` | yes | The merged fix, withheld from the agent, shown to the judge. |
| `edges_named_in_discourse` | no | Edge cases the discussion called out; the judge checks each. |
| `difficulty` | no | 1..5; `--hardest-n` selects by this. Default 3. |

## Corpus status

The corpus has 21 curated `rjmurillo/moq.analyzers` issue->fix fixtures:
the seed fixture (`moq1208-1091.json`) named in #2788 plus 20 remaining
released issue->fix pairs from the follow-up sweep. Corpus authoring is
complete. The calibrated live run still requires API spend and remains the
one owner-gated follow-up step.
