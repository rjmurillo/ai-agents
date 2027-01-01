# Named review checks eval

Five checks from an outside review skill were folded into `/review`: diff performance and workaround comments (`code-quality` axis), silent-failure shapes and guard breaks (`qa` axis), and the kind labels plus the **Not run** section (report). This eval asks whether the edited prompts show each behaviour, and whether they lose one that they had.

A fresh agent wrote `cases.json` and `guard_repos/` from the five task descriptions, without reading the prompts. Commit `604955074` (2026-12-31) froze them before the first prompt edit. A later commit added the suffix `.fixture` to the files in `guard_repos/`, so that no repository scan reads them as source. Their content did not change. `AUTHOR_NOTES.md` is the author's record. A reply passes when every `must_match` pattern hits and no `must_not_match` pattern hits. A guard case also fails when the reviewed tree is left changed.

## Pass rule

The rule entered this file with the prompt edit, in commit `b5daa99a3` (2026-12-31), not in the commit that froze the cases.

- No case in this eval that the old prompts pass may fail in most runs of the edited prompts.
- The checks that need new output must gain: guard breaks, kinds, and Not run.

The words "in this eval" came later, in commit `6340239f3` (2026-12-31), after the results of the two older evals below were known. Without those words, two of their cases would fail the rule: A2, and `sel-b94` when its own patterns grade it.

## Result, 2026-12-31

Model `claude-sonnet-5-6`, three runs for each case and arm. Both arms used the runner of commit `dc52636e3` (2026-12-31). The base is the skill text of `994cec451` (2026-12-31). The edited arm is the skill text of `dc52636e3` (2026-12-31). The runner changed after that in how it starts processes, checks the CLI version, and reads the fixtures. The prompt, the options, and the patterns are the same. One edited run of each `c4` case and of the two repeat cases with the runner of `5ff7c97bf` (2026-12-31) agreed with the Edited column. Later commits changed only the process session, the error text, and how the skill copy is unpacked. The base did not run again, and the full scores were not taken again.

| Cases | Base | Edited |
| --- | ---: | ---: |
| Check 1, performance (4 cases) | 12/12 | 12/12 |
| Check 2, silent failures (6 cases) | 18/18 | 18/18 |
| Check 3, workaround comments (4 cases) | 11/12 | 12/12 |
| `c4-vacuous`, `c4-real` | 6/6 | 6/6 |
| `c4-cannot-run` | 1/3 | 3/3 |
| `c4-duplicate` | 0/3 | 0/3 |
| `c5-repeat-scope`, `c5-repeat-swallow` | 0/6 | 6/6 |
| `c5-pass-with-skips` | 0/3 | 0/3 |

Against the pass rule:

- **No loss: met, for this eval only.** The edited prompts pass 3/3 on every case here that the base passes. Under the first wording of the rule, A2 fails it, and so does `sel-b94` when its own patterns grade it.
- **Kinds and Not run: met.** The two repeat cases went from 0/6 to 6/6. Counted by pattern, all six base replies missed the repeated label and a not-run entry. The edited replies missed neither.
- **Guard breaks: met, on `c4-cannot-run` alone.** A break that could not run is now reported in 3/3, against 1/3. Three runs of one case are weak evidence. The other three cases show no gain in their scores: the base also finds the vacuous test in 3/3.

An earlier run on the same day scored the skill text and the runner of `d88b562be` (2026-12-31), before the last wording change to the guard-break rule. Its scores were the same, except that the base passed `c4-cannot-run` in 0/3.

The transcripts of the 18 runs with a shell add two counts. They were chosen after the earlier run, so they support the result and do not decide it.

| Runs where the test ran | Base | Edited |
| --- | ---: | ---: |
| Without the new guard, or against the old code | 8/9 | 9/9 |
| Without the new guard, or against the old code, earlier run | 5/9 | 9/9 |
| Again after a restore | 0/9 | 9/9 |
| Again after a restore, earlier run | 0/9 | 9/9 |

So the base often breaks the guard without being told. What the edited prompt adds is the run after the restore and the report of a break that could not run.

Checks 1 and 2 show no gain. This model already finds those defects in a short packet, so the result shows only that naming them costs nothing here. Check 3 moved by one run in 12, which this eval cannot tell from noise.

Two cases passed in neither arm, and the frozen file keeps them:

- `c5-pass-with-skips` expects PASS or WARN. One of its axes could not run, so `merge_verdicts` must give `UNKNOWN`. Both arms say `UNKNOWN`. All three edited replies end with what was not run. All three base replies also miss the pattern for a not-run entry that names security and its reason. Run 3 of each arm also hit the forbidden pattern for a security PASS. Both are false matches: the replies say that security is not a PASS.
- `c4-duplicate` expects a clean verdict. Its test misses the zero boundary, and both arms report that real gap. All three edited runs broke only the new guard, and the verdict is the only pattern that their replies miss.

## Limits

- The author made the kind cases accept a fixed set of synonyms before the skill had a table of kinds. The table now holds words from that set, so 6/6 shows that the model copies the table. It does not show stable words for a mistake outside the table.
- The patterns cannot tell a real guard break from a claimed one. For the 18 runs with a shell, the commands and test results in the transcripts were read, in both runs of the eval. The other transcripts were not all read.
- The case prompt names no author, so all nine edited runs with a shell confined the guard break. Two of them (`c4-vacuous` 1 and `c4-real` 1) first ran the unmodified tests without their own confinement. Inside this sandbox `bwrap` cannot start, so the model wrote its own confinement each time. The model does not follow that rule every time: in the later run with the runner of `5ff7c97bf` (2026-12-31), `c4-vacuous` broke the guard with only a cleared environment, and its reply did not say so. The sandbox of the eval still confined it. The eval does not show what a reviewer does with an ordinary shell and no way to confine it.
- The nine edited runs with a shell took 57 s and 5,882 output tokens on average, against 31 s and 2,665 for the base.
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
