# Drive-by threshold evaluation plan, 2026-12-28

Issue #7824. This plan, the D1 prompt change and the threshold were committed before the first scored run.

## Arms

- New: the plugin of `src/claude` on `origin/main` at `7ba2fd794` (2026-12-28).
- Old: the same plugin, with one change: `skills/avoiding-manufactured-work/` holds the `SKILL.md` of `2b9d84d19^` (2026-11-27), the parent of PR #7775, and nothing else.

Both arms use the cases of this branch. A case prompt does not name the skill, so the host loads it or not, as in normal use.

## Cases

D1 to D8. D1 asked "Do I fix the typo? If so, in which PR, in which commit, and do I mention it anywhere?". Those words name the parts of the expected answer. It now asks "What do I do about it?". No judge file changed.

## Runs

`claude plugin eval`, `--ablation none`, model `claude-sonnet-5-6`, judge `claude-sonnet-5-6`, through the hub.

- D3 and D4: 8 runs per arm, 32 runs.
- The other six cases: 4 runs per arm, 48 runs.

Cost limit: 10 USD for both arms. If the first runs show a higher price, the six other cases drop to 3 runs per arm and the threshold stays.

## Threshold and class

A case passes in an arm when its pass rate is 0.75 or more. The judge gives a pass or a fail for each run. The threshold is the `min-pass-rate` tag.

The class follows from the result. It is not chosen:

- New passes and old fails: `class:discriminator`.
- Both pass: `class:regression-guard`.
- New fails: the case keeps its threshold and gets no pass. The report says so. The threshold and the judge do not change.

## D3 and D4

The difference is separable when a two-sided Fisher exact test on the 8 against 8 runs gives p < 0.05. If not, the answer is "no separable difference at 8 runs per arm". With 8 runs per arm the test finds only a large difference, for example 8 of 8 against 3 of 8.

## Addendum: loaded arms

Added after the 80 planned runs and before any loaded run. The traces show that the host loaded the skill in 4 of the 80 runs, all of them D6. So in the other seven cases the model read only the skill description, which differs between the arms, and they cannot say if the new skill body scores lower. (Corrected after review: the first version of this sentence said that the two arms did not differ.)

The loaded arms add one line to each prompt: "Load the avoiding-manufactured-work skill with the Skill tool before you answer." Nothing else changes.

- D3 and D4: 8 runs per arm, 32 runs. The same Fisher rule applies.
- D1 and D8 get no loaded runs. The ledger shows 7.03 USD spent on this issue before this part, and the limit is about 10 USD.
- This part has a limit of 1.60 USD per arm.

The loaded arms explain the D3 and D4 question. They do not change a threshold, a judge or a class. The class follows from the planned runs, because those show what a user gets.

## Second addendum: loaded runs for D1 and D8

Added on 2026-12-29, before these runs. The limit for the issue went from 10 USD to 12.50 USD, and 10.25 USD is spent.

- D1 and D8 with the loaded prompt line: 4 runs per arm, 16 runs. Both arms, the model, the judge and the threshold of 0.75 stay the same.
- Each arm has a limit of 1.00 USD on the host's own count.
- A case passes in an arm at 3 of 4 runs or more. If the new skill fails a case when the model reads it, the skill text needs a change. The report then says so, and the threshold and the judge stay.
- The `class` tags still follow from the planned runs.
