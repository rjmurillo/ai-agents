# ADR Debate Log 11: The `_trust` tool and publish grant check

## Summary

- Date: 2026-12-17
- Prior debate log: `ADR-057-debate-log-10.md`, closed. This log covers the edit that answers a review finding on PR #8173.
- Review finding: `build_trust_root` (`evals/agents/run.py`) stages the trust case prompts with their settings, so a committed change to a trust case tool grant reached a paid `--trust` pass with no check.
- Scope: the grant check in `scripts/validation/skill_rewrite_trust_grants.py` (`trust_grants`, `_file_grant`, `_prompt_problem`, `_probe_grant`, `_staged_skill`, `_read`; it started in `skill_rewrite_owner_read.py` and moved there after `/review` round 1), its tests in `tests/validation/test_skill_rewrite_trust_grants.py` and `tests/validation/test_skill_rewrite_owner_read_paths.py`, Decision item 2 and the Consequences of [Amendment 2026-12-17](../analysis/ADR-057-amendment-2026-12-17-retire-owner-read-attestation.md), and the Amendment 2026-12-17 section of `ADR-057-claims-ledger.md`.
- Panel: full six-seat panel (architect, critic, independent thinker, security, analyst, high-level advisor), because the edit adds executable enforcement.
- Settled by the owner before the debate: the human owner attestation stays retired. Seats could not argue to restore it. The same gap for `evals/agents/<agent>/` cases is flagged in the amendment by instruction and is not part of this edit.
- Seat votes are model output, not independent evidence. The exit gates and the mutation runs in the ledger carry the evidence.

## Round 1

Commit under review: `16b4d09eb5` plus the amendment and ledger edits. Votes: six Disagree-and-Commit.

| Seat | Vote | Main findings |
|---|---|---|
| Architect | Disagree-and-Commit | P1: a repeated key in a case prompt passes when the last value is clean, because `skill_cases.parse_frontmatter` keeps the last copy and the probe path rejects repeats. P1: the ledger said "read with" where only the guard reads. P1: "binds the probe tool settings" overstated a check that passes an absent `tools` key. |
| Critic | Disagree-and-Commit | P1: the repeated key. P1: the probe check runs against the inherit-all default. P1: the case check was a two-key denylist, so `allowedTools` and `permission_mode` passed. |
| Independent thinker | Disagree-and-Commit | P1: the repeated key. P1: `allowed_tools: []` is not shown to mean no tools. P1: the unread key list missed `env`, `append_system_prompt`, `plugins`, and `disallowed_tools`. |
| Security | Disagree-and-Commit | P1: parser differential on a repeated key and on key variants. P1: probe check inverted against the inherit default. P2: `RecursionError` on deep JSON. P2: the guard read `HEAD` while the stager copies the working tree. |
| Analyst | Disagree-and-Commit | Wrong sibling-test count, an unanchored `718c19858f` claim, and a condition 5 absence claim with no search behind it. P2: the repeated key. |
| High-level advisor | Disagree-and-Commit | P1: the repeated key. P2: the agent-case gap sat deep in the Consequences. P2: a guard edit meets no judge-path check. |

Changes after round 1 (commit `fa76e933a2`): refuse a repeated key; refuse any prompt key outside eight listed keys and any probe key beyond `name` and `description`; read files from the working tree; refuse a value that nests too deep with a reason. The amendment moves the agent-case gap to the top of the negative list, says the guard pins values and does not prove deny-all, and names the unread keys. The ledger adds the `718c19858f` row from `git show 680237fcaa:evals/agents/owner-read.json` and the condition 5 search.

## Round 2

State under review: `fa76e933a2` plus the edited documents. Votes: Accept from the analyst and the high-level advisor; Disagree-and-Commit from the architect, critic, independent thinker, and security seat.

| Seat | Vote | Main findings |
|---|---|---|
| Architect | Disagree-and-Commit | P2 only: the CRLF claim held for prompts and not for the probe; the amendment omitted `SPEC-plugin-eval-migration.md:279`; the key set is a hand copy; an unreadable file drops the other reasons; the Review trigger had no verb for one clause. |
| Critic | Disagree-and-Commit | P2 only: mixed-type probe keys raised `TypeError`; U+2028 inside a JSON value could split a line for a host reader; a `----` line inside the probe block moved the closing fence; a stale test docstring. |
| Independent thinker | Disagree-and-Commit | P2 only: CRLF probe claim; a docstring firmer than the evidence on inherited tools; the key set not pinned; the 145-prompt check read the working tree and named a commit. |
| Security | Disagree-and-Commit | P1: a trust case directory named after a repo-local skill makes `build_root` (`evals/skills/run.py:71-80`) copy that skill into the staged plugin, and the guard did not look. P2: `sorted` on mixed keys; U+2028; index flags hide edits from the dirty check. |
| Analyst | Accept | P2: sibling test count, the debate log 10 symbols, a stale test docstring. |
| High-level advisor | Accept | P2: the Review trigger read as two triggers; the deny-all caveat belonged in the negative list. |

Changes after round 2 (commit `123e196fd3`): refuse a case name that stages a repo-local skill, with a shipped-skill name still allowed; refuse U+0085, U+2028, and U+2029; require probe fences of exactly `---`, which also refuses a CRLF probe; sort probe keys as strings. The amendment lists each refusal, cites the spec line, says the key set is a hand copy, notes that an index flag hides edits from files only the dirty check covers, and states the Review trigger as three events. The ledger fixes the test counts and the revision form of the 145-prompt check.

## Round 3

State under review: `565a4e4118`. Seats reported P0 and P1 findings only. Votes: Accept from the architect and the independent thinker; Disagree-and-Commit from the high-level advisor, the analyst, and the security seat; Block from the critic.

| Seat | Vote | Main findings |
|---|---|---|
| Architect | Accept | No P0 or P1. Ran 15 prompt and 17 probe mutations; every grant refused. P2: the CI test wording ("cannot see an uncommitted edit") was wrong, and `run_guards.py` still said the guard needs only PyYAML. |
| Critic | Block | P1: a tracked `graders/prompt.md` fits the grader layout, is never read, and the host may run it as a case. Reproduced in a scratch clone with `allowed_tools: ["Bash","Write"]` and `artifact_publish: true`; the refusal returned an empty string. P2: a symlink read could raise `MemoryError`. |
| Independent thinker | Accept | No P0 or P1. Five mutations each failed a test. P2: a sibling test count, an inheritance claim firmer than its source, and the cost of the parser differentials. |
| Security | Disagree-and-Commit | P1: an untracked empty directory named after a repo-local skill is invisible to `git ls-files`, so the staged-skill check missed it while `build_root` copies the skill. P2: `expected_outcome` missing from the unread-value list. |
| Analyst | Disagree-and-Commit | P1: the ledger said seven sibling tests and listed eight functions; the mutation 1 count had no artifact. Every guard anchor, the 145 prompts, and the 5 files matched. |
| High-level advisor | Disagree-and-Commit | P1: the amendment did not say the guard fails to stop a PR that edits the guard, its key set, or its tests. P1: the deny-all caveat sat two bullets from the line that names `[]` and `false`. |

Changes after round 3 (commit `468435bcd1`): read any tracked file named `prompt.md` under `cases/` as a case prompt; take case names from the directory; refuse a file that is not regular; refuse a frontmatter value the reader cannot decode, with the file name. The amendment adds the self-edit sentence and the deny-all clause to the Threat bullet, corrects the CI test wording, and lists `expected_outcome` among the unread values in the guard docstring. The ledger records the head counts: 72 tests, 35 grant cases, and four new mutations (2, 1, 41, and 1 tests failed).

## Round 4

State under review: `6edb4c8424`. Seats reported P0 and P1 findings only. Votes: Accept from the architect, critic, independent thinker, security seat, and high-level advisor; Disagree-and-Commit from the analyst, who moved to Accept after a re-check of the two fixes.

| Seat | Vote | Main findings |
|---|---|---|
| Architect | Accept | No P0 or P1. Ran 22 crafted inputs through the case and probe checks; every grant refused. P2: `scripts/eval/skill_cases.py` is outside `JUDGE_PATHS`; the symlink exemption was unstated. |
| Critic | Accept | No P0 or P1. Tried untracked, hidden, ignored, nested-repo, symlinked, and index-flagged files in a scratch clone; each was refused or harmless. P2: `refusal` did not catch `OSError` from `cases.iterdir()`; the `refusal` docstring omitted the ledger exception; a block scalar in the probe reads as text under PyYAML. |
| Independent thinker | Accept | No P0 or P1. Ran 17 hostile frontmatter inputs. P2: `--disallow-tools` is not reachable through `run_args.py`; an inheritance wording. |
| Security | Accept | No P0 or P1. P2: the self-edit sentence named only the guard; `OSError` from `iterdir` raised a traceback; user-level config and the operator environment were not named. |
| Analyst | Disagree-and-Commit, then Accept | P1: the mutation 3 count (41) was one short of the test file count (42). P1: the mutation results named an older head. Both fixed; the analyst accepted after the re-check. P2: ADR-078 line 415 alone names `owner-read.json`; "under `cases/`" understated what the code reads. |
| High-level advisor | Accept | No P0 or P1. Said another round buys parser-differential hardening that a self-edit defeats. P2: a summary at the top of the amendment; the key set is a hand copy. |

Changes after round 4: `refusal` catches `OSError` and a test covers an unreadable `cases/` directory (73 tests). The `refusal` docstring names the ledger exception. All five mutations re-ran at one head (2, 1, 43, 1, and 1 tests failed). The amendment says the guard reads any tracked `prompt.md` under `_trust/`, exempts a symlinked skill, names the case parser and the stager as unguarded in the same PR, says the guard does not read user-level config or the operator environment, and says the probe is read with PyYAML. Not changed: the `evals/skills/run.py:71-80` cite stays (line 71 starts the staging loop), and the hand-copied key set and the `--disallow-tools` gap stay as disclosed limits.

Change after the full `tests/validation/` run: `test_every_module_the_gate_and_both_runners_load_is_a_judge_path` failed because the guard imports `scripts/eval/skill_cases.py` and no judge path covered it. `JUDGE_PATHS` in `check_skill_rewrite_evidence.py` gains that module (line 320). Three seats had noted the parser sat outside `JUDGE_PATHS`; the test made the gap a failure.

Change after `pre_pr.py`: the Count Ratchets step failed on the guard code (taste complexity of `_refusal_reasons`, and the ruff and scb counts PLR0911, EM102, TRY003, RUF039, `is-true-false-strict`, `verbose-list-append-loop`). The guard now checks that a prompt parses in `_prompt_unreadable`, applies the key and value checks in `_prompt_problem`, and loads the probe in `_load_probe`, checks a list of problems, builds the findings in a comprehension through `_file_grant`, moves the `_trust` reasons into `_trust_reasons`, builds exception messages in a variable, writes the break pattern as a raw string, and compares the publish flag with `json.dumps(...) != "false"`, which refuses `0` and `"false"` as well as `true`. Five further scb counts (`generic-with-any`, `isinstance-bool-exclusion`, `object-type-annotation`, `type-equality`, `defensive-if-return-same`) rose in the first two refactors and were cleared by dropping the typed mapping and the type tests. Behavior is unchanged: the same 73 tests pass and the same five mutations fail 2, 1, 43, 1, and 1 tests, and a sixth mutation that lets `artifact_publish: 0` pass fails 1. The ledger and the amendment cite the new lines.

Changes after `/review` round 1 (head `4143dc29ae`), made with no panel round: the review found the grant check made `skill_rewrite_owner_read.py` too large, too coupled, and too low on cohesion. The check moved to `skill_rewrite_trust_grants.py`, and `_trust_reasons` calls `trust_grants`. `skill_cases.frontmatter_lines` is now the one fence reader, and the guard takes its keys from it. `test_the_trust_prompt_keys_match_the_converter_output` pins the key set to the committed agent prompts, so the key set is no longer a hand copy. `refusal` returns the exception type name when a caught error has no message. The committed-tree test copies bytes. The grant tests moved to `test_skill_rewrite_trust_grants.py` behind shared helpers, because the paths test file lost non-redundancy and coupling points. The amendment says three checks go beyond the brief (the key allowlist, the line-break scan, the staged-skill check) and that only a local pass runs the staged-skill check. The ledger no longer carries the mutation miscount note: at `468435bcd1` the third mutation was reported as 41 failed tests, and the analyst's count of the test file gave 42, and 43 with the next test. Mutation results at `a6a0d85c9a`: 2, 1, 43, 1, 1, 1, 1, and 18 failed tests of 75 for the eight mutations listed in the ledger.

## Round 5

State under review: `affae4e143`, covering the module split, the shared fence reader, the test split, and the docs re-anchor made after `/review` round 1. Seats reported P0 and P1 findings only. Votes: Accept from the architect, critic, independent thinker, and security seat; Disagree-and-Commit from the analyst and the high-level advisor, both resolved below.

| Seat | Vote | Main findings |
|---|---|---|
| Architect | Accept | No behavior change from the move. P1 (docs): the amendment named `_case_grant`, which no longer exists, and named only the old module for the self-edit gap. Fixed. |
| Critic | Accept | Re-ran the eight ledger mutations on an archive copy: 2, 1, 43, 1, 1, 1, 1, 18 failed of 75, the same as the ledger. Ran eight more; each failed 1 to 6 tests. No `GRANT_CASES` entry lost meaning. |
| Independent thinker | Accept | 40 hostile inputs against the shared fence reader and the probe loader. Each was refused or granted nothing. The host reader stays unproved. |
| Security | Accept | No bypass from the split, no fail-open path, no traversal or symlink read in `_read` or `_staged_skill`. `JUDGE_PATHS` covers every module the gate loads. |
| Analyst | Disagree-and-Commit | P1: the stale `_case_grant` name. P1: "no committed prompt carries `model`" was false, since both `_trust` prompts do. Both fixed in the amendment. |
| High-level advisor | Disagree-and-Commit | The staged-skill check goes beyond the brief and the PR body must say so. The names claim more than the code proves, so the PR body carries the limit. The PR body must say the human read is gone, nothing replaces it for the 145 agent cases, and the decision to leave them unguarded is the owner's. |

The advisor point on scope is accepted: the amendment names the key allowlist, the line-break scan, and the staged-skill check as beyond the brief. The PR body repeats it.

## Factual exit gates

Run at `affae4e143`, where the code equals `a6a0d85c9a`. Only docs changed after it.

- `uv run pytest` over `tests/validation/` and six touched test files: 15625 passed, 10 skipped.
- `ruff check`, `ruff format --check`, and `mypy` on `skill_rewrite_owner_read.py`, `skill_rewrite_trust_grants.py`, `run_guards.py`, and `skill_cases.py`: exit 0.
- `check_adr_lifecycle`, `generate_adr_index --check`, `build_all.py --check`, `citation_reverse_pass`, and `check_skill_rewrite_evidence` (0 findings): exit 0.
- `code-qualities-assessment` against `origin/main`: exit 0. The coupling drop of `skill_rewrite_owner_read.py` (8.0 to 7.0) is admitted under issue 7525, no third-party import added.

## Dissent and residual items

- A PR that edits the guard, its key set, its tests, the case parser, or the stager meets no check on the judge path when it gates no body. The amendment says so.
- The guard pins `[]` and `false`. No result shows that `allowed_tools: []` denies tools. The amendment says so.
- The `evals/agents/<agent>/` cases carry no pre-pass grant check. 145 verdict prompts carry the converter constants, and CI parity binds them. Flagged by instruction, not fixed.
- Prompt text, grader text, the probe body, and the values of `name`, `description`, `model`, `max_turns`, `tags`, and `expected_outcome` are unread.

## Decision

Accept. Round 5 ended with four Accept votes and two Disagree-and-Commit votes whose P1 findings are fixed. The grant check ships with Amendment 2026-12-17. Approved to proceed to review and merge gates.
