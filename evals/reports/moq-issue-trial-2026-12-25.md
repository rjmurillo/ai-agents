# Four moq.analyzers issues through the vendored skills

Does the installed plugin help an agent fix a real issue in someone else's
repository? Each case is a closed `rjmurillo/moq.analyzers` issue, replayed on
the commit before its accepted fix.

**Answer: not measurably, on these four. The trial did find one real defect: the
`code-reviewer` agent never loaded its review contract when the plugin came from
`--plugin-dir`.** The `review` skill now gives it the path.

## Setup

- The plugin was loaded with `--plugin-dir`, not from the marketplace cache.
- Model `claude-sonnet-5-6`, effort `medium`, plugin at `0f618177ab` (2026-12-25).
- The agent got the issue text only. It had no network, no `gh` login, no upstream
  history, and no later issue comments.
- `plain` has no plugin. `installed` has the plugin and no hint. `directed` has the
  plugin and one instruction to use its skills to plan, build, test, and review.
- The grade is the shipped test file of the accepted fix, run in a fresh checkout.
  Before any model run, each file failed on the parent commit and passed on the fix.
- The parents of #849 and #1010 pin an SDK that the machine did not have. Only
  their `global.json` roll-forward changed, in every arm.
- These fixes are public and older than the model, so only a difference between
  arms means something.

## Result, one run per cell

Failed shipped tests, with the accepted fix at zero:

| Issue | Accepted fix | plain | installed | directed |
|---|---|---:|---:|---:|
| #1 | PR #20 | 0 of 12 | 0 of 12 | 0 of 12 |
| #849 | PR #886 | 0 of 130 | 0 of 130 | 0 of 130 |
| #1010 | PRs #1017, #1020 | 0 of 164 | 0 of 164 | 4 of 164 |
| #1067 | PR #1086 | 2 of 324 | 2 of 324 | 2 of 324 |
| Cost, 4 runs | | 1.99 USD | 1.65 USD | 5.84 USD |
| Session time, 4 runs | | 34 min | 29 min | 79 min |

Installed alone, the plugin started no skill in 4 of 4 runs.

The `directed` #1010 cell is run 1 of 4. Runs 2 and 3 passed and run 4 failed 2 rows,
so it is not evidence that the skills hurt.

## The failures are not wrong fixes

- **#1067.** The failing row is a wrapper that sets no return value. The shipped
  test calls it an "Accepted false negative". The agents read the wrapper body and
  report it correctly. The price is about 90 to 160 added source lines and a
  suppressed RS1030, where the accepted fix trusts the return type.
- **#1010.** The rows use `!=`, `??`, or a static value on the left of `==`. Moq
  4.18.4 throws on all three (`NotSupportedException` twice, then
  `NullReferenceException`). The accepted fix stays silent on them.

So a shipped test can fail a defensible fix. Read each failure before you count it.

## Defect found: the reviewer had no contract

`code-reviewer` ran in all 7 `directed` baseline runs. It found its
`technical-review` contract in 0 of 7. Its fallback rules forbid `PASS`, so every
review ended in `WARN`.

Its first path uses `${COPILOT_PLUGIN_ROOT:-${CLAUDE_PLUGIN_ROOT:-.claude}}`, which
no host replaces ([ADR-121](../../.project-toolkit/architecture/ADR-121-one-resolver-for-plugin-root-commands.md),
evidence row 6). Its other paths are fixed install folders. A plugin loaded with
`--plugin-dir`, or from a custom `CLAUDE_CONFIG_DIR`, is in none of them.

Three fixes were tried. All runs are `directed`, dated 2026-12-25. The commits of fixes 2
and 3 are on the branch of this pull request, so a squash merge does not keep them.

| Version | Reviews that loaded the contract | Result |
|---|---:|---|
| Baseline, `0f618177ab` | 0 of 7 | |
| 1. Bare `${CLAUDE_PLUGIN_ROOT}` path in the agent file | 7 of 7 | Dropped, see below |
| 2. A sentence in `review` step 4c, `a3f554a0aa` | 0 of 4 | Rejected |
| 3. The same rule before the first `##` section of `review`, `135c4c5c7a` | 4 of 4, then 5 of 5 | Shipped |

- **Fix 1** works, but a changed agent file needs ADR-127 receipts, and a receipt
  needs a probe where the agent's prompt changes the score. On 9 cases with 3 runs
  each (2026-12-25) the drop was 0.0 against a floor of 0.111. The 2026-12-12 record
  `decision-five-agent-prompts-show-no-measurable-mechanism-effect` shows the same
  result on 20 cases. The agent file is unchanged.
- **Fix 2** failed because the sessions skipped the full review on a small diff and
  wrote their own brief. They had read the sentence. They did not reach step 4c.
- **Fix 3** went past the limit of 2 iterations set before the trial, because the gate
  closed the first route. Its pass criterion was fixed before its runs: no reviewer
  may report the contract missing.

Surprise: a rule inside a workflow step changed 0 of 4 briefs. The same rule at the
top of the skill changed 4 of 4. No decision record is committed with this:
`.claude/rules/claude-agents.md` MUST NOT 2 keeps memory changes out of a pull request
that changes a skill.

In one run with fix 1, the review blocked on `r.Status == StatusCodes.Convert(r.Name)`,
a false positive that no shipped test covers. The session then fixed it.

Shipped tests with fix 3, one `directed` run per issue: #1 failed 0 of 12, #849 failed
0 of 130, #1010 failed 2 of 164, #1067 failed 6 of 324. The #1067 patch took another
design: it trusts the type a wrapper extends, where the accepted fix trusts the type
it returns. So it stays silent in `ShouldFlagSetupWithNonFluentExtensionMethod`. The
reviewer read its contract and did not report that gap. The two #1010 rows are `??`
(`ShouldNotFlagNullCoalescingWithExternalDefault`), which Moq 4.18.4 rejects. All four
reviews still ended in `WARN`. On #1067 the cause was two non-blocking findings; the
other three were not examined.

Two more runs on 2026-12-26 tested `20e3a3611b`, the commit with the review fixes. Both
reviewers loaded the contract. On #1 the verdict was `CRITICAL_FAIL`, for a false
positive on `in` constructor parameters, and the patch failed 0 of 13 shipped tests. On #849 the
verdict was `PASS`, and the patch failed 4 of 130: it still warns on a `Returns` call
that does not compile (`ShouldRecognizeReturnValueMethodFromCandidateSymbols`). The
session wrote that code before the review, and the review missed it.

A PR comment then moved the exception for a diff that edits the contract out of step 4c
and into the rule. Two runs on that wording (2026-12-26) loaded the contract, 2 of 2.
#1 failed 0 of 12. #849 failed the same 4 rows, now of 126, and the review said `PASS`.

A second comment made the exception mandatory. One run on #1 with that final wording
(2026-12-26) loaded the contract and failed 0 of 12. No run edited the contract, so the
exception itself is not proved.

The #849 gap comes from the first draft of the code. In 3 of 7 `directed` runs on #849 the
draft already handled it. In the other 4, the review caught it in 2 (one reviewer had
the contract, one did not) and missed it in 2 (both had the contract).

The fix restores the contract; it does not show better patches. With fix 3, #849
(2 of 3 runs) and #1067 (1 of 1) failed more rows than their single baseline run. These
counts are too small to say whether that is chance.

## Tried and dropped

A `build` rule told a bug fix to test every input that reaches the faulty branch.
The rule had to beat the baseline on #1010. It did not: 2 of 4 runs passed before
and 2 of 4 after (only the later 4 also had fix 1). It is not in the plugin.

## Limits

- One run per cell, except `directed` on #1010 with 4 before and 4 after.
- Fix 3 reaches only reviews that start from the `review` skill. A session that calls
  `code-reviewer` directly still depends on the agent's own paths.
- A normal marketplace install was not run. Its cache folder is on the agent's list, so
  the agent may find the contract there.
- One model and one host (Claude Code).
- In the sandbox, 2 `PackageTests.Baseline` tests fail before any change on the three
  newer cases. They are not counted.
- The harness was a one-off script and is not in the repository.

## Also changed

`build` step 3 said "This project has pytest 8+". It ships to every project, and
these four are C#. It now asks for the project's own test framework, and the reference
file no longer treats pytest as the default.

## Open

The `retrospective` agent names its references with the same nested form. It was
not exercised here.
