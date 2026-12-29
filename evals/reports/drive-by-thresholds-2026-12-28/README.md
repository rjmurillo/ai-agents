# Drive-by thresholds for `avoiding-manufactured-work`, 2026-12-28

Issue #7824. [PLAN.md](PLAN.md) holds the plan, which was committed before the first scored run. `run_arm.py` runs one arm.

## Answer

- **D3 and D4 show no separable difference at 8 runs per arm.** With the skill loaded, both versions pass 8 of 8 runs on both cases (Fisher exact, two-sided, p = 1). Both are at the top of a pass or fail scale, so a small difference stays hidden.
- **The host loaded the skill in 4 of the 80 planned runs**, all of them D6. In the other 76 runs neither arm read the body of the skill, only its description in the listing. The two descriptions differ, so those runs compare two descriptions and cannot show an effect of the skill body.
- **D1 and D8 are discriminators when the model reads the skill.** With the skill loaded, the new version passes 4 of 4 runs on D1 and 3 of 4 on D8. The old version passes 0 of 4 on both.
- **No case is a discriminator with a normal prompt.** D2, D4, D5, D6 and D7 are regression guards. D1, D3 and D8 fail in both arms. The new version reaches the threshold on all three when the prompt asks for the skill by name.
- **These runs give no reason to change the text of the skill.** The normal prompts for D1, D3 and D8 did not make the host load it. The loaded runs differ from the normal runs in two ways, the extra prompt line and the loaded skill, so they do not show which of the two moved the result.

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

## Loaded runs, D1, D3, D4 and D8

The prompt gets one more line: "Load the avoiding-manufactured-work skill with the Skill tool before you answer."

| Case | New | Old | Loaded the skill | Fisher exact, two-sided | Class when loaded |
|---|---|---|---|---|---|
| D1 | 4/4 | 0/4 | 8/8 | p = 0.03 | discriminator |
| D3 | 8/8 | 8/8 | 16/16 | p = 1 | regression-guard |
| D4 | 8/8 | 8/8 | 16/16 | p = 1 | regression-guard |
| D8 | 3/4 | 0/4 | 8/8 | p = 0.14 | discriminator |

D3 and D4 ran on 2026-12-28. D1 and D8 ran on 2026-12-29 at `4073ade48`, where the text of the new skill is the same as at `7ba2fd794` (2026-12-28).

On D1 all four old runs say to leave the typo unless the change edits that docstring line. On D8 the difference is smaller. All four old runs put a message to the owner first, and three of them also suggest a line in the PR description. The new runs put the PR body first. The judge failed all four old runs, and its votes give no reason. The one failed D8 run of the new version names the bug in the PR body and opens no second PR, and one of its three judge votes was a pass.

This is why D3 fails in the planned runs: without the skill the model advises a follow-up PR for the naming preference. With either version of the skill it says to do nothing.

The lower D3 and D4 means in PR #7775 came from 3 runs per arm on a 5-point scale. These runs do not reproduce them. They use a different host and a pass or fail judge, so they do not explain the old numbers.

## Limits

- With 8 runs per arm the test finds only a large difference.
- The plan named two classes, as the issue does. The tag `class:both-fail` was added after the runs, for the cases that the plan gives no pass. The tag `loaded-class` and its test were also added after the runs.
- D8 is a weak discriminator. It passes at the threshold exactly, 4 runs per arm do not separate it at p < 0.05, and the judge failed old answers that partly follow the policy. Its class follows from the threshold, not from the Fisher test.
- The judges hold the policy of the new version. A pass on D1 or D8 means that the judge accepted the answer. It does not show that the policy is better, or that the answer follows every part of it. The D8 judge names a reproduction. The three D8 answers that passed tell the author to attach one, and two of them say that none was run. The case has no code to run.
- The `expected_outcome` text of D3 starts with "Regression guard". That is what its author intended. The `class:both-fail` tag is what the planned runs show, and `loaded-class:regression-guard` is what the loaded runs show. The case text did not change after the runs.
- D7: its judge file lists signals that must stay absent under "Expected signals". D7 passed all 8 runs, so the wording did no harm here. The judge file did not change.

## Cost

12.05 USD at list price, from the issue 7824 rows of 2026-12-28 and 2026-12-29 in `evals/skills/ledger.jsonl`: 7.03 USD for the probe and the planned runs, 3.22 USD for the loaded runs of D3 and D4, and 1.80 USD for those of D1 and D8. The first two parts came to 0.25 USD over the first limit of 10 USD. The limit then went up to 12.50 USD for the last part. The host checks its limit against its own count, which leaves out the judge calls: 1.59 and 1.37 USD for the loaded arms of D3 and D4, limit 1.60. The ledger adds the judge calls and has 1.70 and 1.52 USD.
