# ADR-101 claims ledger, agent link exemption, 2026-12-24

Claims in the "Amended 2026-12-24 (issue #8284)" text on the Application B dispatcher bullet of ADR-101 (line 330). Commands ran in the working tree of branch `feat/agents-link-exemption` at base `93df59029e` (2026-12-24), with the ADR amendment, the tests, and the code edit uncommitted. The file under test is `tests/ci/test_verify_dispatch_closure_exempt_links.py`, written `T` in the commands.

| Claim | Kind | Command | Result |
|---|---|---|---|
| `EXEMPT_ROW_CLASSES` gains `agents` and `agents-github` | path | read `scripts/ci/_link_exemption.py` | VERIFIED: the frozenset holds six classes |
| The `agents` row installs `src/claude/agents` at `.claude/agents`, and the `agents-github` row installs `src/copilot-cli/agents` at `.github/agents`, both with `link: true` | path | read both rows of `templates/platforms/binplace.yaml` | VERIFIED |
| No condition of the 2026-11-16 amendment is relaxed | behavior | `git diff 93df59029e -- scripts/ci/_link_exemption.py`, read every hunk | VERIFIED: the only code change is the frozenset literal; the other hunk is docstring text |
| #8129 and #8135 failed the base-ref job on two generated links each and on nothing else | behavior | `get_pr_check_logs.py --pull-request 8129` and `8135`, job `Verify dispatch closure against base` | VERIFIED: each log reads `68 files examined; 0 differ, 0 removed, 0 not in the base ref, 2 new symlinks, 0 unresolved loads, 0 stale, 0 exempt install links` |
| The heads are `b4eeeabed9` (2026-12-13) and `7ce38fd8ac` (2026-12-18) | count | `git ls-remote origin refs/pull/N/head`, `git log -1 --format='%h %cs'` | VERIFIED |
| The change clears both real failures | behavior | replay: verifier at each merge base (`234ea17c36` for #8129, `55a854ad3c` for #8135) with `--head-root` at the pull request head, before and after a swap of `_link_exemption.py` only | VERIFIED: before, 4 links reported, 0 exempt, exit 1 twice, summary equal to the CI log; after, 0 reported, 4 exempt, exit 0 twice |
| Both trees hold Markdown links only at `93df59029e` | absence | `git ls-tree -r 93df59029e -- .claude/agents .github/agents`, modes and suffixes | VERIFIED: 42 entries, all mode 120000, 0 without the `.md` suffix |
| No root, closure path, or import root of the gate lies in either tree | absence | live probe with the verifier's own functions on the work tree | VERIFIED: 18 roots, 70 closure paths, 9 import roots; 0 overlap with each of the six exempt trees |
| `test_the_live_closure_stays_clear_of_every_exempt_install_tree` pins six trees | behavior | negative control: add `"lib"` to the frozenset, run `pytest T`, restore | VERIFIED: 2 failed, 34 passed; both failures are this test |
| `test_an_agent_link_under_an_import_root` kills the import-root condition for both new trees | behavior | negative control: loop over `()` in place of `roots` in `is_exempt`, run `pytest T`, restore | VERIFIED: 7 failed, 29 passed; both parameters of this test fail |
| Rollback: remove the two classes and every new agent link fails again | behavior | negative control: remove both classes from the frozenset, run `pytest T`, restore | VERIFIED: 5 failed, 31 passed; `test_new_agent_links_exit_zero` fails |
| `.github/CODEOWNERS` has a `/templates/agents/` entry | path | read line 41 | VERIFIED |
| `build_all.py --check` passes on this tree | behavior | `uv run python build/scripts/build_all.py --check` | VERIFIED: exit 0. That it fails a drifted agent copy is stated behavior of the check, not re-run here |
| The file stays inside the lifecycle size cap | count | `wc -l` on the ADR | VERIFIED: 499 lines, 2026-12-24 |
| The job is not a required check, and #8129 and #8135 merged with it red | behavior | live `rules/branches/main` required contexts; `gh pr view N --json state,mergedAt` | VERIFIED: nine required contexts, this job is not one; both MERGED (2026-12-14 and 2026-12-20 UTC) |
| The `main` ruleset does not require code owner review | behavior | live `rules/branches/main`, `pull_request` parameters | VERIFIED 2026-12-24: `require_code_owner_review: false`, `required_approving_review_count: 0` |
| The orphan scan skips some agent file shapes, such as a dotted stem | behavior | read `_agent_orphan` in `build/scripts/orphan_outputs.py` | VERIFIED: returns `None` for a directory or a stem with a dot, `True` for a NO-REGEN file |
| `.github/hooks` is a `link: true` row clear of the closure and import roots | path | binplace row `hooks-github`; live probe over roots, closure paths, and import roots | VERIFIED: 0 overlaps for `.github/hooks` and for its target `src/copilot-cli/hooks`, apart from the skipped tree root |
