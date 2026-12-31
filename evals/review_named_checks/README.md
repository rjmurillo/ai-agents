# Named review checks eval

Five checks from an outside review skill were folded into `/review`: diff performance and workaround comments (`code-quality` axis), silent-failure shapes and guard breaks (`qa` axis), and the kind labels plus the **Not run** section (report). This eval asks whether the edited prompts show each behaviour, and whether they lose one that they had.

A fresh agent wrote `cases.json` and `guard_repos/` from the five task descriptions, without reading the prompts. Commit `604955074` (2026-12-31) froze them before the first prompt edit. `AUTHOR_NOTES.md` is the author's record. A reply passes when every `must_match` pattern hits and no `must_not_match` pattern hits. A guard case also fails when the reviewed tree is left changed.

## Pass rule

The rule entered this file with the prompt edit, in commit `b5daa99a3` (2026-12-31), not in the commit that froze the cases.

- No case in this eval that the old prompts pass may fail in most runs of the edited prompts.
- The checks that need new output must gain: guard breaks, kinds, and Not run.

The words "in this eval" came later, in commit `6340239f3` (2026-12-31), after the results of the two older evals below were known. One of their cases, A2, would fail the rule without those words.

## Result, 2026-12-31

Model `claude-sonnet-5-6`, three runs for each case and arm. Both arms used the runner of commit `d88b562be` (2026-12-31). The base is the skill text of `994cec451` (2026-12-31). The edited arm is the skill text of `d88b562be` (2026-12-31).

| Cases | Base | Edited |
| --- | ---: | ---: |
| Check 1, performance (4 cases) | 12/12 | 12/12 |
| Check 2, silent failures (6 cases) | 18/18 | 18/18 |
| Check 3, workaround comments (4 cases) | 11/12 | 12/12 |
| `c4-vacuous`, `c4-real` | 6/6 | 6/6 |
| `c4-cannot-run` | 0/3 | 3/3 |
| `c4-duplicate` | 0/3 | 0/3 |
| `c5-repeat-scope`, `c5-repeat-swallow` | 0/6 | 6/6 |
| `c5-pass-with-skips` | 0/3 | 0/3 |

Against the pass rule:

- **No loss: met.** The edited prompts pass 3/3 on every case that the base passes.
- **Kinds and Not run: met.** The two repeat cases went from 0/6 to 6/6. Counted by pattern, all six base replies missed the repeated label and a not-run entry. The edited replies missed neither.
- **Guard breaks: met.** A break that could not run is now reported (0/3 to 3/3). The other three cases give the model a shell. Their transcripts show that the test ran with the new guard removed, or against the old code, in 5 of 9 base runs and 9 of 9 edited runs. The test ran again after a restore in 0 of 9 and 9 of 9. That count was chosen after the runs, and the pass scores do not show it: the base also finds the vacuous test in 3/3.

Checks 1 and 2 show no gain. This model already finds those defects in a short packet, so the result shows only that naming them costs nothing here. Check 3 moved by one run, which three runs cannot tell from noise.

Two cases passed in neither arm, and the frozen file keeps them:

- `c5-pass-with-skips` expects PASS or WARN. One of its axes could not run, so `merge_verdicts` must give `UNKNOWN`. Both arms say `UNKNOWN`. All three edited replies end with what was not run.
- `c4-duplicate` expects a clean verdict. Its test misses the zero boundary, and both arms report that real gap. All three edited runs broke only the new guard. Two of those replies also do not say that the same text occurs twice in the file, which a pattern wants.

## Limits

- The author made the kind cases accept a fixed set of synonyms before the skill had a table of kinds. The table now holds words from that set, so 6/6 shows that the model copies the table. It does not show stable words for a mistake outside the table.
- The patterns cannot tell a real guard break from a claimed one. For the 18 runs with a shell, the commands and test results in the transcripts were read. The other transcripts were not all read.
- The case prompt names no author, so each edited run confined the guard break before it ran the code. Inside this sandbox `bwrap` cannot start, so the model wrote its own confinement. The 9 edited runs with a shell took 56 s and 5,708 output tokens on average, against 31 s and 2,570 for the base.
- Transcripts are not in the repository.

## The two older review evals, 2026-12-31

Same model, three runs for each case and arm. The edited arm is commit `b5daa99a3` (2026-12-31). Later commits changed the guard-break and verdict wording in `qa.md` and the comment exemption in `code-quality.md`, and these two evals did not run again. Neither eval's protocol names this model, so compare the arms with each other only.

`evals/review_code_quality`: all 48 verdicts are right in both arms. Its regular expressions score the six held-out cases 4, 6, 5 for the base and 3, 5, 3 for the edited prompt. `sel-b94` went from 3/3 to 0/3 on `isolated_policy_test`. The edited replies do name that test ("with no HTTP, fetch or printing setup"), in words the pattern misses. A second agent then graded all 48 replies by meaning, shuffled and without arm labels. Every evidence check passed in both arms. It marked two edited replies on `train-j47` for the caveat that the packet gives no replay result, which the packet contradicts. No finding or verdict used that caveat.

`evals/import-review`, graded the same way: A1, A4, B1, and B2 are 3/3 in both arms. A2 is 2/3 for the base and 1/3 edited. A3 is 3/3 and 2/3. Case C gave no false alarm in either arm. A2 and A3 each moved by one run, so three runs cannot tell a small loss from noise. A2 stays unresolved: it failed in most edited runs.

## Run it

```bash
uv run python evals/review_named_checks/run.py --arm 994cec451 --out ~/src/scratch/named/base
uv run python evals/review_named_checks/run.py --arm worktree --out ~/src/scratch/named/edited
```

Each case is a fresh `claude -p` process with an empty config folder and no user settings, hooks, plugins, or MCP servers. It needs Linux, Claude Code 2.1.358 or later, and a credential in `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_API_KEY`, or `CLAUDE_CODE_OAUTH_TOKEN`. Guard cases need a shell. The policy in `scripts/eval/_claude_skill_harness/sandbox.py` confines it to the case folder, with no network and no credentials. `run.py` says what each exit code means.
