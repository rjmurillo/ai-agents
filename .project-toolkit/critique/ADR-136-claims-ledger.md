# ADR-136 claims ledger, 2027-01-02

Claims in [ADR-136](../architecture/ADR-136-governance-approval-by-edit-kind.md). Commands ran on 2027-01-02 in the working tree of branch `t3/governance-approval-split`, based on `main` at `d5d09c0eca` (2027-01-02).

`LOG` stands for `git log d5d09c0eca --since=2026-12-03T00:00Z --until=2027-01-03T00:00Z --format=%h --`.

| Claim | Kind | Command | Result |
|---|---|---|---|
| The maintainer ordered the split on 2027-01-02 | quote | `t3_thread_read` of thread `32f5b05a-be22-411f-9141-948fd471065e`, message `26b6b2a2-2e18-4a85-9cac-9af5e7eca25b` | VERIFIED: `createdBy: user`, 2027-01-02T16:35:52Z. It orders to split the governance approvals, and names no kind of edit |
| The kinds of edit come from an offer of the factory supervisor | quote | the same thread, message `msg_011Cidq724vDai2G5P5MCfiy` | VERIFIED: `createdBy: agent`, 2027-01-02T15:31:08Z. "edits that only update line references or describe current behavior" go to June or the judge. The same message calls #8702 and #8710 such edits |
| 40 commits changed the folder from 2026-12-03 to 2027-01-02 (`d5d09c0eca`, 2027-01-02) | count | `LOG .agents/governance \| wc -l` | VERIFIED: 40 |
| 11 record edits, 29 others (`d5d09c0eca`, 2027-01-02) | count | one reader read `git show <commit> -- .agents/governance` for each, and a script compared the `Target`, `Owner`, and `Expiry` cells before and after each inventory commit, table below | VERIFIED by one reader, then corrected by the panel: 11 and 29. The script moved 3 commits from 18 and 22, and the panel moved `cac88af2b2` (2027-01-02), `17cd4c752c` (2026-12-25), `e5c80c3944` (2026-12-24), and `262689f336` (2026-12-24). A second script compared every cell of the 8 remaining inventory commits without line numbers: one differs, `b460bc944d` (2027-01-01), in the wording of a description |
| 7 of the 29 changed only entries of `agent-source-divergence.json` (`d5d09c0eca`, 2027-01-02) | count | table below | VERIFIED: 7. Four change digests only; `7937fc9cd5`, `1164f8cf0f`, and `fb5df4bddb` (2026-12-28 and 2027-01-01) also add or remove entries |
| 8 of the 11 changed only `FAIL-OPEN-INVENTORY.md` (`d5d09c0eca`, 2027-01-02) | count | `git show --format= --name-only <commit> -- .agents/governance` for each | VERIFIED: 8 |
| 19 commits changed `FAIL-OPEN-INVENTORY.md`, 11 of them on the maintainer's side (`d5d09c0eca`, 2027-01-02) | count | `LOG .agents/governance/FAIL-OPEN-INVENTORY.md \| wc -l`, and the table below | VERIFIED: 19 and 11 |
| None of the 40 pull requests has an approving review from a person, 2 have one from a bot | count | GitHub GraphQL, `reviews(states: APPROVED)` of each, 2027-01-02 | VERIFIED: 2 with `coderabbitai` (#8147, #8523), 0 from a person |
| MUST 1 came with #1733 on 2026-04-26 and moved with #1788 the same day | behavior | `git log --all --reverse --format='%h %cs %s' -S"approved by a human maintainer" -- '*governance*.md'` | VERIFIED: `352d387adc` (2026-04-26), then `9a9b3049e9` (2026-04-26) |
| No program reads MUST 1 | absence | `git grep -nE "governance\.md.{0,20}MUST.?1\b" -- '*.py' '*.yml'`, and `git grep -n "approved by a human" -- '*.py' '*.yml'` | VERIFIED: no hit in either |
| `main` does not require a code owner review | behavior | `gh api repos/rjmurillo/ai-agents/rules/branches/main`, 2027-01-02 | VERIFIED: `require_code_owner_review` is false, the review count is 0 |
| CODEOWNERS gives the three named files an owner | path | `grep -n "^/.agents/governance" .github/CODEOWNERS` | VERIFIED: three lines, `drift-allowlist.json`, `promotion-exceptions.json`, `promotion-applicability.json` |
| ADR-101 keeps MUST 1 until its Phase 3 and asks for a unanimous ADR to retire it | quote | read the MUST-1 row of "Impact on Dependent Components" | VERIFIED |
| Rule 1 of ADR-101: an advising check may not be the only thing before the trunk | quote | read "Four rules follow", rule 1 | VERIFIED: "It may never be the only thing between a change and the trunk" |
| The factory judge exists on `main` since 2027-01-02 | path | `git log -1 --format='%h %cs %s' d5d09c0eca` | VERIFIED: `d5d09c0eca` 2027-01-02 (#8734) |
| `Target`, `Owner`, and `Expiry` hold decisions. For the other columns the test of Decision 2 decides | quote | read "What this file records, and what it does not" in `FAIL-OPEN-INVENTORY.md` | VERIFIED: "The `Target` column is the policy call"; `Owner` is who answers for the row, `Expiry` the date it is read again |

## The 40 commits

| Commit (all dated 2026-12-04 to 2027-01-02) | PR | Approver under ADR-136 | What changed |
|---|---|---|---|
| `5a5a829931` | #8743 | maintainer | a program added to an existing row |
| `cac88af2b2` | #8744 | maintainer | a program added to an existing row, and its behavior described |
| `a1a7519561` | #8736 | maintainer | a fail-open case added to an existing row |
| `b19ca97fd0` | #8732 | maintainer | promotion-applicability.json and inventory rows |
| `162cb0f0d4` | #8710 | maintainer | words in a `Target` cell |
| `7937fc9cd5` | #8715 | maintainer | digests, and entries added or removed |
| `87646e9f97` | #8709 | maintainer | words in a `Target` cell |
| `b460bc944d` | #8705 | June or the judge | the wording of a description |
| `1164f8cf0f` | #8704 | maintainer | digests, and entries added or removed |
| `4aee932f0c` | #8702 | maintainer | words in a `Target` cell |
| `b779b90d25` | #8694 | maintainer | a rule in SKILL-CREATION-CRITERIA.md |
| `68909a9abd` | #8703 | maintainer | a rule in code-quality.md |
| `91968a9fdd` | #8693 | maintainer | 64 exceptions renewed |
| `0648bff228` | #8682 | June or the judge | line references |
| `1680cb5bf2` | #8633 | June or the judge | line references |
| `fb5df4bddb` | #8585 | maintainer | digests, and entries added or removed |
| `c29ee986c1` | #8567 | June or the judge | line references |
| `17cd4c752c` | #8121 | maintainer | a command that agents run, in doubt |
| `1d80bdf572` | #8376 | maintainer | a new inventory row |
| `0f618177ab` | #8533 | maintainer | a rule in AI-REVIEW-MODEL-POLICY.md |
| `02fa0f5af1` | #8523 | maintainer | a row with an owner and a date removed |
| `7a3fd00a88` | #8473 | maintainer | digests only |
| `e5c80c3944` | #8427 | maintainer | the definition that a parity gate implements |
| `262689f336` | #8471 | maintainer | the reason of a marker that exempts a page from a check |
| `1e51b5ec4b` | #8432 | June or the judge | line references |
| `bd7e536aee` | #8413 | June or the judge | line references |
| `ebaf4a80d7` | #8426 | maintainer | rules in PROJECT-CONSTRAINTS.md and SECURITY-REVIEW-PROTOCOL.md |
| `f9aa553759` | #8415 | June or the judge | references in a description |
| `4c2354cf64` | #8313 | June or the judge | line references |
| `4b86063e76` | #8260 | maintainer | a rule section in HELD-OUT-OPTIMIZATION-POLICY.md |
| `7b46afa5d4` | #8232 | maintainer | a new file, in doubt |
| `fe44420419` | #8147 | maintainer | allowlist entries removed |
| `9055f6868b` | #8106 | June or the judge | a renamed skill and its path |
| `fa54cf9969` | #8107 | maintainer | digests only |
| `7e0842f2a1` | #8085 | maintainer | an example in a standard, in doubt |
| `0f422dfe0d` | #8082 | June or the judge | a moved procedure and its path |
| `0d52513414` | #8021 | maintainer | digests only |
| `10df7e71a0` | #8018 | maintainer | digests only |
| `a8f2b1bbc5` | #8003 | June or the judge | line references |
| `913f39f147` | #8005 | maintainer | a budget table, in doubt |

## Exit gates

| Gate | Result |
|---|---|
| Claims ledger | VERIFIED, this file |
| Documentation accuracy | VERIFIED: each path, section, and setting that the record names exists |
| Self-consistency | FAILED in the first round: Decision 2 called each other column a record of the code, and Decision 1 sent an added program there to the maintainer. Repaired, then VERIFIED |
| Refuting seat (`analyst`, haiku, 348 s) | 4 factual findings, all repaired: "digests only" was wrong for 3 commits, 3 inventory commits changed `Target` words, the ADR-101 paraphrase was loose, the meaning of `Owner` and `Expiry` was not quoted |
