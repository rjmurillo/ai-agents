# Gate-dispatched script usage

Fourteen scripts in the github skill's `pr` and `utils` script folders have no
examples or exit codes in their `--help`. The completion gate dispatches them, and the
`Verify dispatch closure against base` check compares each one byte for byte
with the base ref. Any edit to their source, including a help epilog, fails
that check. Their usage lives here instead.

Run each with `python3`, the way `SKILL.md` shows, using the path in the first column.
Exit codes follow ADR-035 unless a row says otherwise. They come from each
script's header docstring and its exit statements.

| Script | Examples (arguments) | Exit codes |
|---|---|---|
| `utils/check_github_transport.py` | `--output-format json` | 0 check completed, read `transport` for the verdict; 2 plugin lib missing; 3 quota refusal or transport wobble; 4 credential fault |
| `pr/get_pr_context.py` | `--pull-request 123`; `--pull-request 123 --include-diff --include-changed-files`; `--pull-request 123 --field author_is_bot` | 0 ok; 1 invalid parameters; 2 usage or config error; 3 PR not found (`Error.Type` `NotFound`) or API failure; 4 auth |
| `pr/get_pr_checks.py` | `--pull-request 123`; `--pull-request 123 --wait --required-only --timeout-seconds 540`; `--pull-request 123 --required-only` | 0 all passing, skipped, or pending (read `RequiredState`, not the code alone); 1 a check failed; 2 usage or config error; 3 PR not found (`Error.Type` `NotFound`) or API error; 4 auth; 7 timeout with `--wait` |
| `pr/get_pr_review_threads.py` | `--pull-request 123`; `--pull-request 123 --unresolved-only --include-comments` | 0 ok; 1 invalid parameters; 2 usage or config error; 3 PR not found (`Error.Type` `NotFound`) or API failure; 4 auth |
| `pr/get_unresolved_review_threads.py` | `--pull-request 123`; `--pull-request 123 --include-comments --output-format json` | 0 snapshot returned, possibly incomplete (check `fetched_pages_complete`); 2 usage; 4 auth. API and pagination failures return 0 with `success: false`, not 3 |
| `pr/get_unaddressed_comments.py` | `--pull-request 123`; `--pull-request 123 --bot-only --only-unaddressed` | 0 ok; 3 API failure; 4 auth |
| `pr/add_pr_review_thread_reply.py` | `--thread-id PRRT_kwDOExample --body "Fixed in abc1234"`; `--thread-id PRRT_kwDOExample --body-file reply.md --resolve --pull-request 123 --expected-head-sha abc1234` | 0 ok; 2 usage or file not found; 3 API failure; 4 auth. `--resolve` needs an `--expected-*` flag |
| `pr/resolve_pr_review_thread.py` | `--thread-id PRRT_kwDOExample`; `--thread-id PRRT_kwDOExample --expected-pull-request 123`; `--pull-request 123 --all` | 0 ok; 1 a thread failed to resolve; 2 invalid parameters or plugin lib missing; 3 API failure; 4 auth |
| `pr/test_pr_merged.py` | `--pull-request 123`; `--pull-request 123 --exit-100-on-merged` | 0 query succeeded, read `merged`; 2 config error; 3 no such PR (`Error.Type` `NotFound`) or API failure; 4 auth; 100 merged, only with `--exit-100-on-merged` |
| `pr/test_pr_merge_ready.py` | `--pull-request 123`; `--pull-request 123 --expected-head-sha abc1234` | 0 ready to merge; 1 not ready; 2 usage or config error; 3 PR not found (`Error.Type` `NotFound`, do not retry) or API error; 4 auth |
| `pr/wait_for_unresolved_zero.py` | `--pull-request 123`; `--pull-request 123 --interval-seconds 180 --max-wait-seconds 900` | 0 three consecutive zero readings; 1 max wait elapsed; 2 invalid argument; 4 auth |
| `pr/check_suppressed_review_findings.py` | `--pull-request 123`; `--pull-request 123 --dispositions-file dispositions.json` | 0 report printed; 2 pull request number not positive, bad owner or repo, or plugin lib missing; 3 review fetch failed; 4 auth |
| `pr/check_review_thread_resolution_shas.py` | `--pull-request 123`; `--pull-request 123 --repo-path .` | 0 ok; 2 pull request number not positive, bad owner or repo, or plugin lib missing; 3 markdown parser missing or thread fetch failed; 4 auth |
| `pr/run_completion_gate.py` | `--pull-request 123`; `--pull-request 123 --json`; `--pull-request 123 --verify-config-only` | 0 all criteria passed; 1 a criterion failed or errored; 2 config or usage error, including an untrusted config; 3 external error or `verdict: unknown` |

A resolved thread can cite a commit whose change a later commit reverted. Both
`check_review_thread_resolution_shas.py` and `test_pr_merge_ready.py` compare the
cited commit's change to the thread's file with the head. They read SHAs only from the
newest comment of a thread, so a commit cited before a later reply is not checked or
counted. They are advisory: the result changes no exit code and no gate, and a passing
completion gate does not show it.

- The checker gives such a reference the status `change-absent` and counts it in
  `change_absent_count`. `fix_evidence` is `present`, `absent`, `unknown`, or
  `not-checked`. `fix_detail` says why, except for `not-checked`: read `status`
  and `detail` there.
- `test_pr_merge_ready.py` lists it under `ResolvedThreadFixes.References`. `Checked`
  is false when the threads were skipped or not all read.
- `Unknown` and `fix_unknown_count` count references that could not be compared.
  `UnknownReasons` in `test_pr_merge_ready.py` counts them by reason, and the checker
  gives the reason in `fix_detail`. Reasons include a merge commit, a commit that
  did not change the thread's file, a binary file or one over 1 MiB, a fix that only
  moved, repeated, or indented text already in the file (a deleted file still counts as
  gone when the fix added or repeated a line), a file missing from a partial
  clone (git 2.45 or later fetches nothing), a git error or more than 32 MiB of git
  output, and the 30-second budget. `test_pr_merge_ready.py` also counts a commit that is
  missing from the clone or not an ancestor of the head. The checker gives those two
  the status `invalid` or `unreachable`.
- Read the thread again before you act on `change-absent`. A fix that was reworded
  from the first word to the last looks the same as a revert. So does a fix that moved
  into a file over 1 MiB, and a fix with fewer than two new runs of three words or
  symbols when its file was renamed and a line of the fix changed.
- An empty list does not prove that every fix stands. Other new text can match a
  reverted fix by chance. For a match in another file, the checker's `fix_detail` shows
  `moved-to-another-file`. A match in the thread's own file shows nothing, and
  `test_pr_merge_ready.py` counts both in `Present` only. If the fix commit also created
  or renamed the file, all text in the file counts as the fix, so a revert of a small
  part reads as present.
