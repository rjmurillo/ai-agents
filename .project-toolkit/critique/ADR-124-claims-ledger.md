# ADR-124 claims ledger

The draft proposes a design. This ledger records claims about the current tree and receipts.

| Claim | Kind | Check | Result |
| --- | --- | --- | --- |
| The next free ADR number is 124. | count | `uv run --frozen python scripts/validation/check_adr_uniqueness.py --print-next` after the main merge | Returned 124. Main holds `ADR-123-skill-artifact-flow-declarations.md`. |
| The first integrated scan at `8f889d682` exited 10 with 801 highs. | count | Round 1 ledger row for the parent receipt | 801 high, zero critical, exit 10. |
| Round 1 blocked with six votes. | behavior | Read the round 1 table in the debate log | Six Block votes. |
| The `6a8c7e8c8` replay exited 10 with 1,137 highs. | count | Read `.project-toolkit/scratch/readiness-6a8c7e8c8-corpus.log` | `Findings: 1137 total`, `high: 1137`, exit status 10. |
| All 1,137 findings are `unresolved_symbol`. | count | Rerun `run_compilability_check` on the saved assessment and claims | Category counter shows 1,137 `unresolved_symbol`. |
| The split is 817 C#, 287 TypeScript, and 33 Python. | count | Join replay findings to claims by `claim_id` and count `language` | csharp 817, typescript 287, python 33. |
| The findings span 111 files. | count | Count distinct `file` values in replay findings | 111. Mirror copies of skill references account for part of the total. |
| `System` accounts for 153 findings. | count | Count quoted symbols in replay finding descriptions | `System` 153, `IReadOnlyDictionary` 19, `ReadOnlySpan` 17. |
| TypeScript `map` still appears as a finding. | count | Same symbol count | `map` 5. |
| The probe's invented names pass at HEAD. | behavior | Run the regular CLI on `.project-toolkit/scratch/readiness-export-probe` at `f56b96104` | Exit 10 with one finding, `System`. No invented name is reported. |
| The replay took 12 minutes 56 seconds and 328,940 KiB peak RSS. | count | GNU time output in the corpus log | `12:56.16` elapsed and `328940` maximum RSS. |
| Removing shortcuts added 223 raw findings in round 1. | count | Round 1 P0 2 in the debate log | 87 C-family plus 136 Python stdlib. |
| Commit `f915118ec` added scope and literal handling. | behavior | `git log -1 --format='%h %s' f915118ec` | `fix(doc-accuracy): resolve verified example bindings`. Ancestor of HEAD. |
| Commit `3c2a56c1b` added the vendored SDK marker. | behavior | `git log -1 --format='%h %s' 3c2a56c1b` | `fix(doc-accuracy): add an external-sdk marker for vendored SDK docs (#7423)`. |
| Exit 10 means findings met the threshold; exit 1 means inconclusive. | behavior | `doc_accuracy.py --help` exit code table | 10 and 1 as stated. |
| Hermes has a 399-file pack budget. | count | `grep -n packMaxFiles templates/platforms/hermes*.yaml` | `packMaxFiles: 399`. |
| The scanner has six tracked copies. | count | Round 1 ledger row for `git ls-files '*doc-accuracy/scripts/doc_accuracy.py'` | Claude, Codex, Copilot CLI, Cursor, Hermes delivery, and Muse. |
| The probe versions are .NET SDK 10.0.404, reference pack 10.0.15, TypeScript 5.9.3, Node 26.13.1, and mypy 2.4.1. | behavior | Round 1 ledger probe rows | Versions match the Linux probe host. |
| The related ADR links resolve. | path | `ls` each linked ADR file | ADR-115, ADR-121, and ADR-122 exist. |

## Rejection claims (2026-12-24)

| Claim | Kind | Check | Result |
| --- | --- | --- | --- |
| Targets landed before the adapter. | behavior | `git show --stat 777e89842b`. After a squash merge, fetch the pull request ref first. | Adds `README.md`, `cases.json`, and `corpus.json` only. |
| 27 canonical documents hold 65 C# fences at `9ab622853b`. | count | Sum `fences` in `evals/adr-124-dotnet-proof/corpus.json` | 27 and 65. |
| Every score and finding count for the proof arm. | count | `uv run python scripts/eval/eval_dotnet_declaration_proof.py --output report.json` | Exit 1. T1 to T6 met, T7 missed. Scores and counts match `results/report.json`. Wall time and peak RSS change on every run, so the record quotes the committed run. |
| The scanner took 5.46 seconds and 298,956 KiB on the 27 documents. | count | `scanner_cost` in `results/report.json`, measured by the same command | 5.04 seconds of it indexed the repository. |
| Occurrences are 597 and 114 in canonical documents, 770 and 120 in copies. | count | `canonical_occurrences` and `generated_occurrences` in `results/report.json` | Match. |
| No invented .NET name in either document set. | absence | `payoff` in `results/report.json`, causes in `labels.json` | 0 of 76 and 0 of 70 leftover names. |
| 124 of 1,622 current and 111 of 571 older names had no bound receiver. | count | `kinds` under `payoff` in `results/report.json` | dependent 124, sum 1,622. dependent 111, sum 571. |
| The proof drops 3 current and 93 older bare names. | count | `dropped` under `payoff` in `results/report.json` | 3 and 93. |
| 3 canonical documents hold no measured fence and 7 nested C# examples. | count | Rows with `fences` 0 in `corpus.json`, then a read of each document at its blob | `BCL-REVIEW-METHODOLOGY.md` 2, the CVA skill 1, the Aspire integration guide 4. |
| One canonical document with a C# fence is outside the corpus. | count | `git grep -lE '^\s+```(csharp\|cs\|c#)' 9ab622853b -- '*.md'`, less the copies | `aspire-dev/site-specific-rules.md`, one indented fence with Aspire names. |
| No recorded run shows the 331,036 KiB limit of T6. | absence | `git grep -n -e 331036 -e 331,036 -e 331_036` over the branch | Only the harness and trial documents hold it. The recorded replay peak is 328,940 KiB. |
| Two invented package names existed before the repairs. | behavior | `git grep -nE 'LogInfo\(\|DoesNotThrow' d41431afe6`, then the XML documentation of Microsoft.Extensions.Logging 10.0.9 and xunit.assert 2.9.3 | `security-best-practices.md` line 156 and `DOTNET-BCL-STANDARDS.md` line 266 at that commit. Neither member is documented. |
| Proof would clear 10 of 22 marked documents. | count | `markers` in `results/report.json` | 10 retirable, 12 not. `marker_summary` splits the 12 into 10, 1, and 1, and counts 9 mixed. |
| Four more marked source documents hold no C#. | count | `git grep -n "doc-accuracy: external-sdk" 9ab622853b`, less the corpus, copies, tests, evals, and marker syntax examples | PyYAML, python-frontmatter, Stripe, and NextAuth. |
| This repository tracked no C# source at `9ab622853b`. | absence | `git ls-tree -r --name-only 9ab622853b`, filtered on `.cs`, `.csx`, and `.csproj` | No rows. |
| Round 2 returned six Block votes on 2026-12-19. | quote | Issue #7501 disposition comment and the body of #8244 | Both state it. |
