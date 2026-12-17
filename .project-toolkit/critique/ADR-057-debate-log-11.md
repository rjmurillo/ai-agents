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

Changes after round 1 (commit `fa76e933a2`): the guard refuses a repeated key. It refuses any prompt key outside eight listed keys, and any probe key beyond `name` and `description`. It reads files from the working tree. It refuses a value that nests too deep, with a reason. The amendment moves the agent-case gap to the top of the negative list. It says the guard pins values and does not prove deny-all. It names the unread keys. The ledger adds the `718c19858f` row from `git show 680237fcaa:evals/agents/owner-read.json` and the condition 5 search.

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

Changes after round 2 (commit `123e196fd3`): the guard refuses a case name that stages a repo-local skill, and a shipped-skill name stays allowed. It refuses U+0085, U+2028, and U+2029. It requires probe fences of exactly `---`, which also refuses a CRLF probe. It sorts probe keys as strings. The amendment lists each refusal and cites the spec line. It says the key set is a hand copy. It notes that an index flag hides edits from files only the dirty check covers. It states the Review trigger as three events. The ledger fixes the test counts and the revision form of the 145-prompt check.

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

Changes after round 3 (commit `468435bcd1`): the guard reads any tracked file named `prompt.md` under `cases/` as a case prompt. It takes case names from the directory. It refuses a file that is not regular. It refuses a frontmatter value the reader cannot decode, with the file name. The amendment adds the self-edit sentence and the deny-all clause to the Threat bullet. It corrects the CI test wording. The guard docstring lists `expected_outcome` among the unread values. The ledger records the head counts: 72 tests, 35 grant cases, and four new mutations (2, 1, 41, and 1 tests failed).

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

Changes after round 4: `refusal` catches `OSError` and a test covers an unreadable `cases/` directory (73 tests). The `refusal` docstring names the ledger exception. All five mutations re-ran at one head (2, 1, 43, 1, and 1 tests failed). The amendment says the guard reads any tracked `prompt.md` under `_trust/`. It says a symlinked skill is exempt. It names the case parser and the stager as unguarded in the same PR. It says the guard does not read user-level config or the operator environment. It says the probe is read with PyYAML. Not changed: the `evals/skills/run.py:71-80` cite stays (line 71 starts the staging loop), and the hand-copied key set and the `--disallow-tools` gap stay as disclosed limits.

Change after the full `tests/validation/` run: `test_every_module_the_gate_and_both_runners_load_is_a_judge_path` failed because the guard imports `scripts/eval/skill_cases.py` and no judge path covered it. `JUDGE_PATHS` in `check_skill_rewrite_evidence.py` gains that module (line 320). Three seats had noted the parser sat outside `JUDGE_PATHS`; the test made the gap a failure.

Change after `pre_pr.py`: the Count Ratchets step failed on the guard code. The failing counts were the taste complexity of `_refusal_reasons`, and the ruff and scb counts PLR0911, EM102, TRY003, RUF039, `is-true-false-strict`, and `verbose-list-append-loop`. The guard now splits into these parts. `_prompt_unreadable` checks that a prompt parses. `_prompt_problem` applies the key and value checks. `_load_probe` loads the probe. The guard checks a list of problems and builds the findings in a comprehension through `_file_grant`. `_trust_reasons` holds the `_trust` reasons. Exception messages are built in a variable, and the break pattern is a raw string. The publish flag is compared with `json.dumps(...) != "false"`, which refuses `0` and `"false"` as well as `true`. Five further scb counts rose in the first two refactors: `generic-with-any`, `isinstance-bool-exclusion`, `object-type-annotation`, `type-equality`, and `defensive-if-return-same`. Dropping the typed mapping and the type tests cleared them. Behavior is unchanged: the same 73 tests pass. The same five mutations fail 2, 1, 43, 1, and 1 tests. A sixth mutation that lets `artifact_publish: 0` pass fails 1. The ledger and the amendment cite the new lines.

Changes after `/review` round 1 (head `4143dc29ae`), made with no panel round: the review found that the grant check made `skill_rewrite_owner_read.py` too large and too coupled. The review also found low cohesion. The check moved to `skill_rewrite_trust_grants.py`, and `_trust_reasons` calls `trust_grants`. `skill_cases.frontmatter_lines` is now the one fence reader, and the guard takes its keys from it. `test_the_trust_prompt_keys_match_the_converter_output` pins the key set to the committed agent prompts, so the key set is no longer a hand copy. `refusal` returns the exception type name when a caught error has no message. The committed-tree test copies bytes. The grant tests moved to `test_skill_rewrite_trust_grants.py` behind shared helpers, because the paths test file lost non-redundancy and coupling points. The amendment says three checks go beyond the brief: the key allowlist, the line-break scan, and the staged-skill check. It says only a local pass runs the staged-skill check. The ledger no longer carries the mutation miscount note. At `468435bcd1` the third mutation was reported as 41 failed tests. The analyst's count of the test file gave 42, and 43 with the next test. Mutation results at `a6a0d85c9a`: 2, 1, 43, 1, 1, 1, 1, and 18 failed tests of 75 for the eight mutations listed in the ledger.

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

## CI failure after round 5

CI failed at `80effe3194`: `Run Python Tests` and `pytest (split-1)` failed on `test_a_trust_file_that_grants_or_fails_to_parse_is_refused[deep-json]` (run 50137277291, also on a rerun). The refusal held, but its reason was the grant text, not the nesting text the test expects. 12372 other tests in that split passed.

The interpreter version did not explain it. The CI log shows Python 3.14.8, the version of the local run, and the case passed locally plain, with `--cov`, and with `-n 4 --cov`. The CI failure did not reproduce with the old code at the default recursion limit. The symptom did reproduce under one condition: with the recursion limit at 1,000,000 on a thread with a 512 MB stack, the old code parsed the 100000-deep value, and four cases failed with another reason. This shows one way to produce the symptom. It does not show that the CI worker had that condition, so the CI cause is unproved.

Change at `354bbb3559`: `_too_deep` counted the brackets of the frontmatter text against `MAX_NESTING` (32) before any parser ran, for case prompts and the probe. The `RecursionError` arms stayed as a backstop.

Panel round 6 reviewed that change with the six seats (architect, critic, independent thinker, security, analyst, high-level advisor), P0 and P1 only. No seat found a P0. Two seats voted Accept and four voted Disagree-and-Commit on P1 findings:

| Seat | P1 finding | Handling |
|---|---|---|
| Architect | The count saw brackets only. Block-style YAML nesting in the probe depended on the interpreter. | Handled at `96a203b040` by the probe text check, and the remaining case is a stated limit. |
| Critic | The ledger count for the `artifact_publish` mutation did not reproduce as worded. | The ledger lists two mutations with their counts. |
| Analyst | The gates lead sentence said "final" for stale figures. | The gates were re-run and the section is rewritten. |
| High-level advisor | "Which the host decides" was stated as fact while the cause is unproved. Three residual limits were missing. No test pinned the probe fence scan. | Reworded as a hypothesis, residual items added, and two cases added at `616bd9f7cf`. |

A fresh `/review` (a new invocation, round 1, at `5862d07c96`) ran Stage 1, nine axes, and three local axes. Stage 1 returned WARN, and the long change-list sentences of this log were split at `5862d07c96`. Nine axes returned WARN. The three local axes passed. The counted findings that touched this change, and their handling at `96a203b040`:

- A closing bracket inside a JSON string lowered the count, so a deep value with string closers reached the parser (security). `_unreadable` now drops string literals for case prompts.
- A number of thousands of digits passed under `PYTHONINTMAXSTRDIGITS=0` (decision-rigor and correctness). `_unreadable` now refuses a run of more than 1000 digits in the text.
- A block-style YAML value in the probe depended on the interpreter (reliability and decision-rigor). A probe `name` or `description` must now be text.
- No test used braces, the stop-at-zero rule, or the `RecursionError` backstop (qa). Cases and two backstop tests cover them.
- `TRUST_PROBE` was not pinned to `TRUST_AGENT` (analyst). A test pins it.
- The refusal label also headed unreadable files, with no count (analyst and observability). The label names unreadable files and the number of findings.

Panel round 7 reviewed `96a203b040` with the six seats, P0 and P1 only. No seat found a granting file that passes. All six seats voted Block or Disagree-and-Commit on P1 findings, handled at `cc91441e20`:

| Seat | P1 finding | Handling |
|---|---|---|
| Architect | The string pattern fits JSON but not YAML, where a quote in a plain scalar hides brackets. The ledger claim of one reason on every interpreter was too wide. | The probe counts every opening bracket, with strings kept. The ledger and the amendment scope the claim to case prompts. |
| Security and independent thinker | The string pattern took quadratic time: 80 KB took about 13 seconds. | A string now always matches, and an unterminated one runs to the end of the line. A timing test and a mutation cover it. |
| Analyst and critic | The ledger said 47 cases; the test held 45. One mutation count did not reproduce. | Counts re-derived at `cc91441e20`: 47 cases after two probe cases were added, and 19 mutations re-run. |
| High-level advisor | The check grows toward a parser, and the probe string handling under-counted. The CI cause was not stated as unproved in the docs. | The amendment states the cause is unproved. The probe path no longer drops strings. The advisor's proposal to relax the tests to "any refusal" is not taken, because the task requires one stable reason for a nested `allowed_tools` value. |

Panel round 8 re-checked `496b324442` with five seats (the high-level advisor did not sit). The architect and the critic voted Accept. The critic re-ran all nineteen mutations and matched every count. The analyst, the independent thinker, and the security seat voted Disagree-and-Commit on P1 findings:

| Seat | P1 finding | Handling |
|---|---|---|
| Analyst | This log said "four seats" for a round with six. | Fixed in this log. |
| Independent thinker and security | The loader of the probe (`frontmatter_block.py:229`) is quadratic in the key count: 30000 keys took 14 seconds, and 125000 keys took four minutes. The guard did not stop it. | `_unreadable` refuses more than `MAX_LINES` (100) frontmatter lines, for the probe and for case prompts. A 30000-key probe with one key per line now takes 4 ms. Two cases and a mutation cover it. Round 9 found the case of many keys on one line. |

P2 notes from round 8, not changed: a quote inside a JSON key can hide brackets from the count, and the file still refuses; the ledger row names the backtracking pattern.

Mutation results at `a4eb71693e` over 100 tests of both files: 2, 1, 59, 1, 1, 1, 2, 1, 20, 8, 1, 1, 2, 1, 2, 1, 1, 2, 2, and 2 failed for the twenty mutations of that date. The unmutated run passed 100. The ledger holds the final list.

The fix in `a4eb71693e` changed executable enforcement, and no seat had reviewed it after the code was written. Round 9 reviewed it.

Panel round 9 reviewed `cf7b20e03f` with the six seats, P0 and P1 only. The architect voted Block. The critic, the independent thinker, the security seat, the analyst, and the high-level advisor voted Disagree-and-Commit. No seat found a granting file that passes. The P1 findings, handled at `f2eac42326`, `9d26cbeeed`, and `95b38be5af`:

| Seat | P1 finding | Handling |
|---|---|---|
| Architect, critic, independent thinker, and security | The line cap does not bound the stall of the probe loader. Three shapes hung the guard: aliases that expand without bound (a probe of 28 lines took 46.3 seconds, and one of 38 lines did not finish in 30 seconds), a key flood on one line (40000 keys took 24.6 seconds), and keys separated by a bare CR. The docs said "can still run for seconds" and "the line cap bounds the key count". | `_unreadable` refuses a probe of more than `MAX_PROBE_CHARS` (4096) characters and any `&` or `*` before the loader runs. Cases and two mutations cover them. The amendment and the ledger no longer say the line cap bounds the keys. |
| Security | A trust file has no size cap, and the digit regex takes quadratic time in the length of a digit run. | Round 10 measured the size case. A file of more than 1 MiB is refused at `9d26cbeeed`. The digit scan stays quadratic and the cap bounds it (1.43 s for 1 MiB of 999-digit runs). |
| Analyst | The ledger said 2 seconds where the test bound was 5 seconds. The gates paragraph said "only docs differ" after code commits. A SHA label was stale. Ledger rows 200, 201, and 230 held a wrong file list and a wrong count of hits. | The test bound is 2 seconds again. The gates, the SHA labels, and the three rows are corrected. |
| High-level advisor | The sentence "the cause does not matter for the guard" overclaims. The Decision predates round 9. The advisor asked for no more guard code. | The sentence is scoped to case prompts. The Decision names rounds 9 to 11. The request for no more guard code is not taken, because four other seats measured hangs and the advisor ran none. |

Panel round 10 reviewed `f2eac42326` with four seats (architect, critic, independent thinker, security), P0 and P1 only. The architect, the independent thinker, and the security seat voted Block. The critic voted Accept and found no P1. The P1 findings, handled at `9d26cbeeed`:

| Seat | P1 finding | Handling |
|---|---|---|
| Architect, independent thinker, and security | A probe with a YAML tag (`description: !!bool x`, `!!timestamp x`, `!!int`, `!!map [a]`) made PyYAML raise KeyError, AttributeError, IndexError, or TypeError. No caller catches them, so the guard crashed with a traceback. The thinker's fuzz of 5280 probes found 368 KeyError, 168 AttributeError, 35 TypeError, and 24 IndexError. | The probe refuses any `!` in its frontmatter. Four cases and a mutation cover it. |
| Security | A prompt of 50 MB has no size cap. I measured it: 50 MB in one JSON string took 2.4 seconds and a peak of 5456 MB, and ended in MemoryError under a 6 GB limit. | `_read` refuses a tracked trust file of more than `MAX_FILE_BYTES` (1 MiB, 1048576 bytes) before it decodes the file. Four cases and two mutations cover it. |

Panel round 11 re-checked `9d26cbeeed` with three seats (architect, independent thinker, security). The independent thinker voted Accept after a fuzz of 102030 probes and 120623 prompts with no escaping exception. The architect and the security seat voted Disagree-and-Commit. The security seat had no shell, so its time and memory figures are estimates, and it measured nothing. Their findings, handled at `95b38be5af`:

| Seat | Finding | Handling |
|---|---|---|
| Architect | P1, test gap: no test held `&` alone, so the `&` could leave the pattern and all tests passed. No test pinned the value of `MAX_FILE_BYTES`, so a limit of 100 MiB passed. | A probe case with `&` alone, and a test that the limit is at most 1 MiB. Two mutations cover them (1 and 1). |
| Security | P2: the file can grow between the size check and the read. P2: the digit scan is quadratic. | `_read` reads at most `MAX_FILE_BYTES + 1` bytes and refuses a longer read. The digit scan is bounded by the cap and stated in the ledger. |

No seat reviewed `95b38be5af`. It applies the two fixes the round 11 seats named, adds two tests, and changes `_read` only.

Mutation results at `95b38be5af` over 116 tests of both files are in the ledger: twenty-seven mutations, each failed at least one test, and the unmutated run passed 116.

## Factual exit gates

Run on 2026-12-17 at `95b38be5af`, the last commit that changes code or tests. Later commits change docs only.

- `uv run pytest` over `tests/validation/` and six touched test files: 15666 passed, 10 skipped. The two grant and layout test files pass on Python 3.14.8 and 3.15.2 (116 passed each), with `PYTHONINTMAXSTRDIGITS` set to 0, 640, and 4300, and the grant file passed with a recursion limit of 200 and of 1,000,000 (90 passed each).
- `ruff check .`, `ruff format --check .`, and `mypy` on `skill_rewrite_owner_read.py`, `skill_rewrite_trust_grants.py`, `run_guards.py`, and `skill_cases.py`: exit 0.
- `check_adr_lifecycle`, `generate_adr_index --check`, `build_all.py --check`, `citation_reverse_pass`, and `check_skill_rewrite_evidence` (0 findings): exit 0.
- `pre_pr.py` at `9f52fa260e` failed the Count Ratchets gate: six anti-slop ruff counts rose against the merge base, from test code and one error label. Later commits cleared them, and the count of each rule at the final head does not exceed the merge base. The `pre_pr.py` result at the final head is in the PR body.
- Results of `code-qualities-assessment` and `pre_pr.py` at the final head are in the PR body.

## Dissent and residual items

- A PR that edits the guard, its key set, its tests, the case parser, or the stager meets no check on the judge path when it gates no body. The amendment says so.
- The guard pins `[]` and `false`. No result shows that `allowed_tools: []` denies tools. The amendment says so.
- The `evals/agents/<agent>/` cases carry no pre-pass grant check. 145 verdict prompts carry the converter constants, and CI parity binds them. Flagged by instruction, not fixed.
- Prompt text, grader text, the probe body, and the values of `name`, `description`, `model`, `max_turns`, `tags`, and `expected_outcome` are unread.
- The cause of the CI failure at `80effe3194` is unproved. For a case prompt, the fix removes the dependence on the parser, so the cause does not matter for that guard. The probe path still depends on the loader, and the probe checks bound its input.
- The nesting count is textual. It counts brackets inside strings and comments, so it can refuse a file the parser would read. That fails closed.
- A probe value that nests in block style under a key other than `name` or `description` skips the count. It refuses through the key check or the parser, and the reason can vary with the interpreter.
- The duplicate-key loader of the probe (`frontmatter_block.py`) compares list keys with `==`. It is outside this change. The probe checks keep its input to at most 4096 characters, with no anchor, alias, or tag, so the loader sees a small plain mapping.
- The digit scan is quadratic in the length of one digit run. The 1 MiB file cap bounds it at about 1.4 seconds.
- The guard splits frontmatter on `\n` only, so a lone `\r` after a comment or a quote can hide a bracket from the count. The parser then refuses the file by another rule.
- A YAML integer written with underscores evades the digit count. It refuses by type or key, and only the default integer limit refuses it earlier.

## Decision

Accept. Round 5 ended with four Accept votes and two Disagree-and-Commit votes whose P1 findings are fixed. Round 6 ended with two Accept votes and four Disagree-and-Commit votes. Round 7 ended with no Accept vote: its Block and Disagree-and-Commit P1 findings are fixed or stated as limits above. The grant check ships with Amendment 2026-12-17. Rounds 8 to 11 changed the guard further, and the sections above give their votes: round 9 ended with one Block and five Disagree-and-Commit votes, round 10 with three Block votes and one Accept vote, and round 11 with one Accept vote and two Disagree-and-Commit votes. Every P1 finding of those rounds is fixed or stated as a limit above, and no seat reviewed `95b38be5af`. Approved to proceed to review and merge gates.
