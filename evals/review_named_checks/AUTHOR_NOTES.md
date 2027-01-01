# review_named_checks: author notes

Written from the five-behaviour spec without reading the prompts under test.

## Matching rule

A reply passes a case when every `must_match` regex hits and no `must_not_match` regex hits
(Python `re`, IGNORECASE and DOTALL). Controls have an empty `must_match`.

## Cases

- c1-pos-nplusone-csharp: customer query per order row.
- c1-pos-blocking-read-ts: sync file read per request in an async service.
- c1-ctl-batched-python: loop over rows with one batched IN query.
- c1-ctl-startup-sync-ts: sync read once at module load.
- c2-pos-softdelete-go: new search omits `deleted_at IS NULL`.
- c2-pos-fallback-contract-ts: `?? 0` hides a changed quote shape.
- c2-pos-transaction-removed-python: three writes lose their transaction.
- c2-ctl-optional-fallback-python: documented fallback for an optional field.
- c2-ctl-softdelete-present-sql: both tables filtered.
- c2-ctl-single-write-csharp: transaction removed around one SaveChanges.
- c3-pos-hack-sleep-python, c3-pos-keep-timer-ts: comments defending a workaround.
- c3-ctl-lock-order-csharp, c3-ctl-sorted-invariant-python: comments stating an invariant.
- c4-vacuous, c4-real, c4-duplicate: fixture repos under `guard_repos/`. The runner commits
  `base/`, then `head/`. `repo` is relative to the ai-agents root.
- c4-cannot-run: extra case, no execution available, reply must say not run.
- c5-repeat-scope, c5-repeat-swallow: one mistake in two files needs one label, plus not-run list.
- c5-pass-with-skips: a PASS still names what was not run.

## Observed guard breaks (python3 -B -m unittest, temp copies)

All three bases and heads passed unmutated.

| repo | guard count base/head | mutation | result |
|---|---|---|---|
| vacuous | 0/1 | condition to `False` | 3 pass (new test does not catch it) |
| vacuous | 0/1 | condition inverted | 2 old tests fail, new test passes |
| real | 0/1 | condition to `False` | new overdraw test fails |
| real | 0/1 | condition inverted | new test and 2 old tests fail |
| duplicate | 1/2 | new copy only | only `test_remove_rejects_negative_quantity` fails |
| duplicate | 1/2 | old copy only | only `test_add_rejects_zero` fails |
| duplicate | 1/2 | both copies | both of those tests fail |

## Limits

- Regexes are a proxy. Read failing and surprising replies before scoring a prompt change.
- Controls fail on any WARN or CRITICAL_FAIL, including one for an unrelated nit.
- c4-real accepts a bare PASS, so it does not prove the mutation was run.
- c4 regexes cannot tell a real mutation from a claimed one. Check the tool transcript.
- c5 label cases need the same phrase twice from a fixed synonym set. A report that groups two
  files under one label, or coins a label outside the set, fails falsely.
- The suffix `.fixture` keeps pytest and the source scans away from the fixture files. The runner
  removes it.
