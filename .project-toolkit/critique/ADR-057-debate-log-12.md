# ADR Debate Log 12: The `_trust` grant check, review of the final head

## Summary

- Date: 2026-12-17
- Prior debate log: `ADR-057-debate-log-11.md`, closed at round 10, the cap in the Round Cap section of `debate-protocol.md`. This log restarts at round 1.
- Why a new log: log 11 held a re-check after its tenth round, and the last code commit of that re-check, `95b38be5af`, had no seat review. A Stage-1 `/review` of `cfe0efb973` named both as a gap in the full-panel rule for executable enforcement.
- Scope: the grant check in `scripts/validation/skill_rewrite_trust_grants.py` and its tests, as in log 11, at the final head.
- Panel: full six-seat panel (architect, critic, independent thinker, security, analyst, high-level advisor), because the edit adds executable enforcement.
- Settled by the owner before the debate: the human owner attestation stays retired. The same gap for `evals/agents/<agent>/` cases is flagged in the amendment by instruction and is not part of this edit.
- Seat votes are model output, not independent evidence. The exit gates and the mutation runs in the ledger carry the evidence.

## Carried over from log 11

A three-seat re-check, held while log 11 was open and not a round of log 12, re-checked `9d26cbeeed` with three seats (architect, independent thinker, security). The independent thinker voted Accept after a fuzz of 102030 probes and 120623 prompts with no escaping exception. The architect and the security seat voted Disagree-and-Commit. The security seat had no shell, so its time and memory figures are estimates, and it measured nothing. Their findings, handled at `95b38be5af`:

| Seat | Finding | Handling |
|---|---|---|
| Architect | P1, test gap: no test held `&` alone, so the `&` could leave the pattern and all tests passed. No test pinned the value of `MAX_FILE_BYTES`, so a limit of 100 MiB passed. | A probe case with `&` alone, and a test that the limit is at most 1 MiB. Two mutations cover them (1 and 1). |
| Security | P2: the file can grow between the size check and the read. P2: the digit scan is quadratic. | `_read` reads at most `MAX_FILE_BYTES + 1` bytes and refuses a longer read. The digit scan is bounded by the cap and stated in the ledger. |

No seat reviewed `95b38be5af`. It applies the two fixes the seats of that re-check named, adds two tests, and changes `_read` only.

## Round 1

Commit under review: `cfe0efb973`. Its code and tests equal `95b38be5af`. All six seats ran on Python 3.14.8 and 3.15.2 where they ran code. Votes: four Accept, two Disagree-and-Commit. P0 and P1 findings only.

| Seat | Vote | Main findings |
|---|---|---|
| Architect | Accept | No P0 or P1. 38 prompt and 38 probe variants and a fuzz of about 14000 inputs passed no granting file. Worst case 1 MiB input: 0.51 s on 3.14.8 and about 1.5 s on 3.15.2. |
| Critic | Accept | No P0 or P1. 95 hand-built cases and 60000 mutations passed no granting file. 25 of the 27 ledger mutations matched at first; the two that did not match used an edit weaker than the ledger describes, and the described edit matched. Six mutants survive: the values of `MAX_NESTING` and `MAX_LINES`, the `except ValueError` arm of `_prompt_unreadable`, brace-closer counting, `"\n".join` as `" ".join`, and the symlink exemption of `_staged_skill`. |
| Independent thinker | Disagree-and-Commit | P1: a bare CR in a case prompt value passed the guard. `allowed_tools: \r[]` read as `[]` through `json.loads`, which treats CR as whitespace, and no check refused CR. Other readers (npm `yaml`, js-yaml, PyYAML) read the line as a string or raised. No reader produced a grant, and the host reader is unproved. |
| Security | Disagree-and-Commit | No P0. P1 outside the scope of this edit: a paid `--agent` pass runs no grant check, so a verdict prompt with `allowed_tools: ["Bash","Write"]` passes `refusal(repo, "qa", trust=False)`. Ledger row 204 and the amendment flag this by instruction. No hang, crash, or memory blowup in 750000 fuzzed inputs. The host (`claude plugin eval` 2.1.351) accepts a repeated key and takes the last. One host run before the credentials were unset cost about USD 0.0039. |
| Analyst | Accept | No P0 or P1. Five wrong claims in the documents, none in the guard: log 11 said later commits change docs only (`cfe0efb973` changes a code comment), ledger row 201 said two memory notes name the retired file (they say "owner read"), the amendment called one hash "the restored hash" for a file that holds two, row 205 has no line range for `_read`, and the full test selection failed 23 tests in a fresh clone. |
| High-level advisor | Accept | No P0 or P1. Priority: merge. Another round has no measured defect behind it. One P2 not tested: `run_guards.py` puts no repo root on `sys.path`, so a stale `skill_cases.py` from another checkout would raise `AttributeError`. |

Changes after round 1:

- Commit `5752c90a8f` adds CR to the line-break check (`_EXOTIC_BREAKS`). A file with a bare CR, or CRLF, now refuses with "holds a line break other than LF". Two cases cover a bare CR in `allowed_tools` and in `artifact_publish`. The CRLF and bare-CR flood cases expect the new reason. Dropping `\r` from the pattern fails 5 tests. The two test files hold 118 tests and pass on Python 3.14.8 and 3.15.2.
- Log 11, the amendment, and ledger row 201 are corrected for the analyst findings. The amendment names both hashes of the removed file.
- The 23 failures the analyst saw are in three git-hook test files of a fresh clone. The same files pass in the real worktree, which the Stage-1 review and the exit gates below confirm. The analyst did not run them on `origin/main`.
- The `--agent` gap, the six surviving mutants, and the `sys.path` note are not changed. The first is flagged by instruction. The other two are not P0 or P1 and no criterion requires them.

## Round 2

Commits under review: `5752c90a8f` (the CR check) and `e3ee691d7a` (the documents), the delta from `cfe0efb973`. Votes: four Accept, two Disagree-and-Commit. All six seats ran on Python 3.14.8 and 3.15.2 where they ran code.

| Seat | Vote | Main findings |
|---|---|---|
| Architect | Accept | No P0 or P1. The bare CR is refused for prompts and the probe. About 190000 fuzz candidates per interpreter, one with an injected hidden grant, found no other bypass. Dropping `\r` fails 5 tests. |
| Critic | Accept | No P0 or P1. 26 characters at every position passed no grant. Dropping `\r` fails the same 5 tests. |
| Independent thinker | Disagree-and-Commit | No P0. P1: dropping U+0085 or U+2029 from the pattern failed 0 of 118 tests, and each is the only barrier for its character. P2: a TAB at the start or end of a prompt value passes the guard, and the same line fails to parse as YAML. The repository reader still reads the value as `[]` or `false`, so it is no grant by that reader. |
| Security | Accept | No P0 or P1. 254 characters and two-character sequences gave 203854 guard calls per interpreter with no escaped exception and no grant. The no-grant result for CR bypasses rests on the `splitlines` reader alone, because PyYAML and the Bun model both raise on the line. One host run wrote a cost of 0. |
| Analyst | Disagree-and-Commit | P1, not from the delta: a probe with a doubled opening fence (`---`, `---`, `name: zz`, `tools: Bash`, `---`) reads as empty frontmatter through the repo loader. A reader that closes the block at a later fence reads `tools: Bash` as a key. The analyst found two such regexes as literals in the `claude` 2.1.351 binary and could not prove that either loads agent files. Two document errors: log 11 said `96a203b040` added `_depth` (it was `cc91441e20`), and two lines pointed to an exit-gates section this log lacked. |
| High-level advisor | Accept | No P0 or P1. 5950 cases per interpreter and 400000 fuzzed inputs found no grant. P2: a CR anywhere in a trust file now refuses, the body included, and `probe-key-flood-bare-cr` no longer reaches the 4096-character cap, which `probe-over-char-limit` still covers. `.gitattributes` sets `eol=lf`, so no committed file holds a CR on Windows. |

Changes after round 2:

- Commit `ce07113524`: the probe check counts fence lines and refuses any count other than two. Two cases cover a doubled opening fence and a fence in the body. Dropping the count fails 2 tests.
- Commit `a6717652e4`: four cases pin NEL and PS, in a prompt and in the probe. Dropping `\x85`, `\u2028`, or `\u2029` now fails 2 tests each.
- Log 11 no longer says that `96a203b040` added `_depth`; `cc91441e20` did. The exit gates of the final head are in the section below.
- Not changed: a TAB at a value edge (P2, no grant by the repository reader), and the CR-anywhere refusal (P2, intended).

## Round 3

Commits under review: `ce07113524` (the probe fence count), `a6717652e4` (NEL and PS cases), and `1efac910d1` (the documents), the delta from `e3ee691d7a`. Votes: three Accept, one Disagree-and-Commit, two Block. All six seats ran on Python 3.14.8 and 3.15.2 where they ran code. Two seats (security and analyst) saw uncommitted edits to the guard and its tests in the worktree while they ran. Both said they reviewed `1efac910d1` as committed.

| Seat | Vote | Main findings |
|---|---|---|
| Architect | Accept | No P0 or P1. 30 probe shapes against five emulated readers and 40 control-character inputs passed no key beyond `name` and `description`. |
| Critic | Accept | No P0 or P1. 23 shapes and 30000 random ones passed none. P2: two mutants survive (count only exact `---` lines, and skip the last line), ledger row 205 does not name the two-fence rule, and a `tools:` line at column 0 inside a quoted scalar passes (no YAML parser reads it as a key; it predates the delta). |
| Independent thinker | Block | P1: a doubled opening fence is already two fence lines, so the count is 2. With a closer that the count does not see (`---x`, `--- # end`, or none) or a whitespace-only block, the probe passed, and a regex that closes the block at the first `\n---` reads `tools` through js-yaml and npm `yaml`. The repo loader reads an empty block. The thinker did not show that any host loader reads it this way. The pinned test `test_a_probe_with_an_empty_block_and_a_prompt_with_an_outcome_pass` accepted an empty block on purpose. |
| Security | Block | P1: the same bypass with `---x`, `--- #c`, or `---.` as the last line. The five frontmatter regexes the seat extracted from the `claude` 2.1.351 binary read nothing from this shape, so the Block drops to Disagree-and-Commit if the panel counts only host-proven readers. A prompt has no fence count, and a second block after a clean first block passes; only a whole-file multi-document reader sees it. Counting lines that start with `---` closed it in a copy. |
| Analyst | Disagree-and-Commit | P1: the same shape (`---x`, `--- x`, `---# c`), with the same reader and the same host evidence. The fix named is `ln.startswith("---")`. P2: the line ranges of ledger row 205 were stale. |
| High-level advisor | Accept | No P0 or P1. 31 probe shapes against six readers: only a whole-stream `parseAllDocuments` reader saw `tools` on a passing shape, and the probe docstring states that the body is not read. P2: decide whether bodies need a whole-stream check. |

Changes after round 3:

- Commit `85491f4f35`: the probe check refuses a probe with no `name`, which closes every shape with an empty block. It also counts each line that starts with `---` as a fence, which counts `---x`, `--- #c`, and `---.`. The test that accepted an empty block now covers only the prompt. Seven cases cover the empty block, a loose closer, a doubled fence with no closer, a whitespace block, a four-dash body line, a loose last line, and a fence on the last line without a newline. Dropping the fence count fails 7 tests, dropping the `name` check fails 2, counting only exact `---` lines fails 4, counting by `_FENCE.fullmatch` fails 3, and skipping the last line fails 2.
- The line ranges of ledger row 205 and the `trust_grants` line of row 204 are updated.
- Not changed: a second block after a clean first block in a prompt, and a `---` line inside a block scalar. Both are P2 and no reader that takes the first block reads a key from them.

## Round 4

Commits under review: `85491f4f35` (the probe name and fence checks) and `8c7cb67e57` (the documents), the delta from `1efac910d1`. Votes: three Accept, two Disagree-and-Commit, one Block. All six seats ran on a copy or a clone of the commit, and the worktree held no uncommitted edit.

| Seat | Vote | Main findings |
|---|---|---|
| Architect | Accept | No P0 or P1. 218036 fuzzed probes, 5992 of which passed the guard, showed no key beyond `name` and `description` to a reader that takes the first block. P2: a multi-block or whole-stream reader reads a key from an indented `  ---` line in a scalar and from a YAML body after the closing fence. |
| Critic | Disagree-and-Commit | No P1 that lets a granting file pass a strict reader. P1 (document): ledger row 205 listed an empty probe block both as passing and as refused, and its first sentence omitted the new rules. P2: a quoted scalar with `tools: Bash` at column 0 passes; no test pins an opening fence of exactly `---`. |
| Independent thinker | Disagree-and-Commit | Probe `description: "a` then `tools: Bash` then `c: x"` passes. PyYAML reads two keys and a line-oriented reader reads `tools`. npm `yaml` and js-yaml raise on it. The thinker did not show that the host reads it. The shape predates the round 4 delta. |
| Security | Block | P1: the same shape, with double-quoted, single-quoted, and `permissionMode: bypassPermissions` variants. `claude plugin validate --strict --json` (2.1.351, no model call) listed the probe under the `name` written inside the quoted scalar, so the host reads a top-level key from inside a scalar. The seat did not observe `tools`, and no oracle for tools exists. The round 3 critic had filed the shape as P2. |
| Analyst | Accept | No P0 or P1. About 2070 shapes through 10 block extractors and 5 readers; the only hits came from a line-regex scanner, a whole-stream reader, and an error-tolerant reader on a quoted scalar. P2: row 205 text contradicted itself, the row 204 SHA label was stale, a null `name` passes, and a body line after a form feed or NBSP and `---` passes. |
| High-level advisor | Accept | No P0 or P1. 24 shapes, 10 of which passed, through six readers; none read a key beyond the two. P2: `name:` or `name: ''` passes the name check. |

Changes after round 4:

- Commit `61500af55f`: the probe needs a `name` that is non-empty text. Each frontmatter line must be one `name:` or `description:` line with its text, and the line count must equal the key count, so a quoted or folded value cannot span lines. Nine cases cover a null name, an empty name, double and single quoted values that span lines, a repeated key inside a scalar, a folded scalar, a blank line, a comment line, and a quoted key. Dropping the one-line check fails 7 tests, the line-count comparison 1, the line pattern 1, and testing `name` by presence 2.
- Ledger rows 204 and 205 and the amendment follow the code: line ranges, counts (114 grant tests, 84 cases, 140 in both files), the refusal list, and thirty-nine mutations. The empty-block sentence that contradicted the refusal case is removed.
- Not changed: a body line after a form feed, NBSP, or other separator and `---`, and a YAML mapping in the probe body. The body is not read, and `trust_grants` states it. A whole-stream reader sees such a body.

## Round 5

Commits under review: `61500af55f` (the one-line probe key rule) and `b3a4c71801` (the documents), the delta from `8c7cb67e57`. Votes: six Accept. All six seats ran on a clone of the commit, and the worktree held no uncommitted edit.

| Seat | Vote | Main findings |
|---|---|---|
| Architect | Accept | No P0 or P1. 60000 fuzzed values and 70 hand shapes went through PyYAML, npm `yaml`, js-yaml, a line regex, and `claude plugin validate --strict --json` with no extra key. P2: `description: ~` passes. |
| Critic | Accept | No P0 or P1. About 100 shapes and 60000 random probes showed no extra key. P2: loosening the line pattern to `(?:name\|description):.*` still passes all tests, and the guard does not pin the probe `name` to `TRUST_AGENT`. |
| Independent thinker | Accept | No P0 or P1. 30010 generated shapes (8978 passed the guard) and about 2400 host runs showed no extra key. The guard forces one line per parsed key, so a value that spans lines is refused. P2: the host reads `name: 1e3` and `0o7` as numbers, a `---` inside a value changes the name the host reads, and `"x"#y` reads differently. None adds a key. |
| Security | Accept | No P0 or P1. 120000 generated probes (14353 unique passing) through nine readers showed no extra key. The host named the same agent as PyYAML in 26 of 31 passing shapes; the other five fall in the P2 classes above. |
| Analyst | Accept | No P0 or P1. 207240 probes (94026 passed) showed no extra key. Every SHA, line number, and count in the documents matched. P2: one amendment sentence was stale, "description must be text" is not enforced for a null value, and the tests pin the path of the probe, not its `name`. |
| High-level advisor | Accept | No P0 or P1. 11858 shaped probes and 60000 random ones showed no extra key. The PR ships. |

Changes after round 5: the amendment sentence about a host that reads the block by lines is replaced by the one-line rule, and the sentence on a probe `name` or `description` says that neither can be a list or a mapping and that the `name` is non-empty text. No code changed.

## Round 6

Commits under review: `61a21cb890` (a null probe description refuses, and the linear-time test times only the guard call) and `ae5056e5aa` (the amendment and the ledger), the delta from `69f1417a19`. Votes: six Accept. The architect, critic, independent thinker, and advisor ran code. The security and analyst seats had no shell and read the source only, so they did not run the tests.

| Seat | Vote | Main findings |
|---|---|---|
| Architect | Accept | No P0 or P1. 23 probe variants on Python 3.14.8 and 3.15.2 gave the same result: `null`, `Null`, `NULL`, `~`, `null # c`, and a bare `description:` refuse with one reason. 143 tests pass on both. Dropping the null check fails 3 tests. A backtracking string regex fails 2 of the 6 timing cases. P2: an empty description passes. |
| Critic | Accept | No P0 or P1. Every null spelling refuses with one reason, the committed probe passes, and 143 tests pass on both interpreters. P2: an empty description (`""`, `>`, `\|`) passes, as an absent one does. |
| Independent thinker | Accept | No P0 or P1. 143 of 143 pass on both interpreters. A quadratic mutant fails the timing test at 13.6 s of CPU. P2: the old guard also passes the new timing test, because its scan was already linear and the edit moved only the timer. A stall that uses no CPU would not register in `process_time`. A whitespace-only `name` passes. |
| Security | Accept (source read only) | No P0 or P1. The loader is the strict `SafeLoader` subclass, and a present `description` that parses to `None` now refuses. No tests were run. |
| Analyst | Accept (source read only) | No P0 or P1. Counts match the code: 117 grant tests, 87 cases, 143 in both files, forty mutations, and the ranges in ledger row 205. P2: an empty text description passes. The probe cases of the timing test stop at `MAX_PROBE_CHARS` before the string scan, so only the prompt cases exercise `_JSON_STRING`. |
| High-level advisor | Accept | No P0 or P1. No null or non-text probe value passes, and 143 tests pass on both interpreters. |

Changes after round 6: this section, the residual list, and the decision. No code changed.

## Factual exit gates

Run on 2026-12-17 at `a9fd07f7e2`, the merge of `origin/main` at `ac8354c010` into the branch. The last commit that changes code or tests is `61a21cb890`. The commits after it change documents only, and the commit that adds this section changes this log only.

- `uv run pytest` over `tests/validation/` and the nine test files this branch touches: 15693 passed, 10 skipped.
- The two grant and layout test files pass 143 tests on Python 3.14.8 and on 3.15.2, each with `PYTHONINTMAXSTRDIGITS` set to 0, 640, and 4300. These runs were made at `61a21cb890`.
- `ruff check .` and `ruff format --check .` (17125 files): exit 0. `mypy` on the six source files of the diff: two `no-any-return` errors at `check_skill_rewrite_evidence.py:131` and `:165`, lines this branch does not change (it adds one path to a tuple in that file). The other five files are clean, and the mypy ratchet of `pre_pr.py` passes.
- `check_adr_lifecycle`, `generate_adr_index --check`, `build_all.py --check`, `citation_reverse_pass`, and `check_skill_rewrite_evidence`: exit 0.
- `pre_pr.py`: exit 0. No validation blocked the gate. Of 137 validations, 3 did not prove their contract: one advisory (`validate_active_plan_closeout`, 3 findings) and two skips (`validate_spec_contradiction`, no pull request resolved in the run, and `validate_review_marker`, exempt by policy).
- Mutations are in ledger row 205: forty runs in all, each failed at least one test. The last one, at `61a21cb890`, drops the null description check and fails 3 tests.

## Dissent and residual items

- The P2 findings of rounds 3 to 6 stay open, and none shows a key beyond `name` and `description` to a reader that takes the first block. They are: a `---` inside a value changes the name the host reads, a number-like `name` (`1e3`, `0o7`) is text in PyYAML and a number in the JS readers, `"x"#y` reads differently in the host, an empty text `description` (`""`, `>`) passes as an absent one does, a whitespace-only `name` passes, the CPU-time bound of the timing test does not see a stall that uses no CPU, the guard does not pin the probe `name` to `TRUST_AGENT`, and the line pattern has no test that fails when it loosens to `(?:name|description):.*`.
- A probe body is not read. A reader of the whole stream sees a body that is a YAML mapping as a second document. The `trust_grants` docstring states this.
- A case prompt has no fence count. A second block after a clean first block passes. No reader that takes the first block reads a key from it.
- No oracle for `tools` exists: `claude plugin validate` shows the agent name only. The host reader of a paid pass is unproved. The guard fails closed where it can.
- The six mutants the critic found in round 1 survive: the values of `MAX_NESTING` and `MAX_LINES`, the `except ValueError` arm of `_prompt_unreadable`, brace-closer counting, the join character of the line scan, and the symlink exemption of `_staged_skill`. They are test gaps, not code defects.
- A paid `--agent` pass runs no grant check on the 145 verdict prompts. Flagged by instruction in the amendment, not fixed here.
- Every item in the residual list of log 11 still holds.

## Decision

Accept. Rounds 1 to 6 of this log ran the six seats on the final guard. Round 1 ended with four Accept and two Disagree-and-Commit votes, round 2 with four Accept and two Disagree-and-Commit, round 3 with three Accept, one Disagree-and-Commit, and two Block, round 4 with three Accept, two Disagree-and-Commit, and one Block, round 5 with six Accept, and round 6 with six Accept. Every P1 finding of rounds 1 to 4 is fixed at `5752c90a8f`, `ce07113524`, `85491f4f35`, or `61500af55f`, with cases that fail when the check is dropped, or is stated as a limit above. Round 6 reviewed the null description rule of `61a21cb890` and the timing test. The grant check ships with Amendment 2026-12-17.

