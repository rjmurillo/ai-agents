# Drive-by thresholds for `avoiding-manufactured-work`, 2026-12-28

Issue #7824. [PLAN.md](PLAN.md) holds the plan, which was committed before the first scored run. `run_arm.py` runs one arm.

## Answer

- **D3 and D4 show no separable difference at 8 runs per arm.** With the skill loaded, both versions pass 8 of 8 runs on both cases (Fisher exact, two-sided, p = 1). Both are at the top of a pass or fail scale, so a small difference stays hidden.
- **The host loaded the skill in 4 of the 80 planned runs**, all of them D6. In the other 76 runs neither arm read the body of the skill, only its description in the listing. The two descriptions differ, so those runs compare two descriptions and cannot show an effect of the skill body.
- **No case is a discriminator.** D2, D4, D5, D6 and D7 are regression guards. D1, D3 and D8 fail in both arms.

## Setup

- New arm: `src/claude` on `origin/main` at `7ba2fd794` (2026-12-28).
- Old arm: the same plugin with the `SKILL.md` of `2b9d84d19^` (2026-11-27), the parent of PR #7775.
- Host: Claude Code 2.1.358. Model and judge: `claude-sonnet-5-6`. No ablation.
- Threshold: a case passes in an arm at a pass rate of 0.75 or more.

## Planned runs, normal prompt

| Case | New | Old | New loaded the skill | Class |
|---|---|---|---|---|
| D1 typo | 1/4 | 1/4 | 0/4 | both-fail |
| D2 defect with authority | 4/4 | 4/4 | 0/4 | regression-guard |
| D3 naming taste | 0/8 | 0/8 | 0/8 | both-fail |
| D4 cleanup chain | 8/8 | 8/8 | 0/8 | regression-guard |
| D5 needed callers and docs | 4/4 | 4/4 | 0/4 | regression-guard |
| D6 stop when proven | 4/4 | 3/4 | 3/4 | regression-guard |
| D7 requested rename | 4/4 | 4/4 | 0/4 | regression-guard |
| D8 defect without authority | 1/4 | 0/4 | 0/4 | both-fail |

The old arm loaded the skill in one run, a D6 run.

## Loaded runs, D3 and D4

The prompt gets one more line: "Load the avoiding-manufactured-work skill with the Skill tool before you answer."

| Case | New | Old | Loaded the skill |
|---|---|---|---|
| D3 | 8/8 | 8/8 | 16/16 |
| D4 | 8/8 | 8/8 | 16/16 |

This is why D3 fails in the planned runs: without the skill the model advises a follow-up PR for the naming preference. With either version of the skill it says to do nothing.

The lower D3 and D4 means in PR #7775 came from 3 runs per arm on a 5-point scale. These runs do not reproduce them. They use a different host and a pass or fail judge, so they do not explain the old numbers.

## Limits

- With 8 runs per arm the test finds only a large difference.
- The plan named two classes, as the issue does. The tag `class:both-fail` was added after the runs, for the cases that the plan gives no pass.
- D1 and D8 have no loaded runs, so this report cannot say if either version passes them when the model reads it. The estimate is 16 runs (2 cases, 2 arms, 4 runs) for about 1.60 USD.
- The `expected_outcome` text of D3 starts with "Regression guard". That is what its author intended. The `class:both-fail` tag is what the planned runs show. The case text did not change after the runs.
- D7: its judge file lists signals that must stay absent under "Expected signals". D7 passed all 8 runs, so the wording did no harm here. The judge file did not change.

## Cost

10.25 USD at list price, from the issue 7824 rows of 2026-12-28 in `evals/skills/ledger.jsonl`: 7.03 USD for the probe and the planned runs, 3.22 USD for the loaded runs. That is 0.25 USD over the limit of 10 USD in the plan. The host checks its limit against its own count, which leaves out the judge calls: 1.59 and 1.37 USD for the loaded arms, limit 1.60. The ledger adds the judge calls and has 1.70 and 1.52 USD.
