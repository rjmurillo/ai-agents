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
