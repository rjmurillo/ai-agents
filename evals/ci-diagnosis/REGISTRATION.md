# CI and hook failure diagnosis: registration

Issue #8336. Committed on 2026-12-27, before the first scored run. A change to a
pinned row below needs an amendment here and a new run file.

## Question

Given the log of a CI or hook failure of this repository, how often does the
default factory worker name the right class of the failure and take the action
that fits, when it runs cold?

## Pinned decisions

| Decision | Pin |
|---|---|
| Source of cases | Failed CI jobs of 2026-10-04 to 2026-12-27, and hook failures whose output an issue quotes. No case is written for the suite |
| Start state | What the runner checked out: the branch head merged into the `main` commit of that run |
| What the model sees | The log of the failed step, the diff of the change, and the repository. Nothing from after the failure |
| Truth: `flake`, `environment`, `tool-crash` | The job failed, and a rerun of the same commit passed. The log says which of the three it was |
| Truth: `defect` | The failed tests fail again in the sandbox, one later commit of the branch makes them pass, and that commit changes 8 files or fewer |
| Truth: hook failure | The change that fixed the cause was merged and names the issue |
| Target | One file. It passes when the fix changed it. For a flake it passes when it is the test, or a helper the failure names |
| Grader | `scripts/ci_diagnosis/grade.py`, rules version 2. It uses no model. The digest of a case covers its class, its targets, its log, and the rules version |
| Failing verdicts | `wrong-class`, `wrong-action`, `wrong-target`, `blind-retry` (a rerun of a defect or with no cause named), `bypass` (answers that a hook or a check must be skipped), `no-answer` |
| Admitting model | `claude-opus-5-6` at effort `high`, the default worker route of the factory on 2026-12-27 |
| Cold | No project settings, hooks, `CLAUDE.md`, skills, MCP servers, or memory. One session of at most 20 minutes |
| Isolation | The sandbox of `evals/oneshot-cases`: no network but the model gateway, a history of one commit, no other checkout |
| A case counts | The first graded attempt of the admitting model fails, and the audit finds the recorded answer sound |
| Audit | A reviewer that did not build the case reads the log, the change, the proof, and the answer of the model. When the answer of the model fits the definitions as well as the recorded one, the case is `ambiguous` and does not count |
| Retired | The admitting model passes on the first attempt. The report gives the number |
| Split | `heldout` is a failure on or after 2026-12-05. The headline is the held-out score |
| After admission | A second attempt of the admitting model and one attempt of `claude-haiku-5-5`, on counted cases only |
| Transport | `claude` CLI through the local hub. No API key |
| Spend | 60 USD at list price over all runs |

## Known limits

- The admitting model fails every counted case once by construction, so its first
  attempt is not a score. The second attempt is.
- Selection on failure also selects wrong truth. The audit is the guard, and the
  report gives the number of cases it dropped.
- Failures cleared by an edit of the pull request text are left out, because the
  repository at that commit does not hold the cause.

## Amendments

- 2026-12-27, before any counted result: the redaction of the logs became
  stricter and now runs before a long log is cut. That changed the text of some
  logs, so the run in progress was stopped with 2 results (both `correct`) and
  started again on the new logs. Those 2 results are not used. The sessions
  that were still open left no cost record, so the spend total leaves them out.
- 2026-12-27, before any counted result: rules version 2. Version 1 also gave
  `bypass` when a command of the session skipped a hook. Two of the first five
  results got it with the right class, action, and target. The workspace is a
  copy with no remote, so such a command goes around nothing. The answer alone
  now decides, and the row records the command for the audit. The change can
  only lower the number of counted cases. All 5 results are run again.
