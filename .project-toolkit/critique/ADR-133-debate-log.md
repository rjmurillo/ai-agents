# ADR-133 debate log

## Summary

- Issue #7688 (2026-11-26), ADR-087 Open Requirement 11. Reviewed 2026-12-25.
- Outcome: consensus in round 1. Three accept, three disagree-and-commit, no
  block. Status moves to `accepted`.
- Factual checks are in the [claims ledger](ADR-133-claims-ledger.md).
- Related work: PR #3430 (2026-07-27) added the lock, PR #7784 (2026-11-27)
  added the operating-system lock, PR #8289 (2026-12-20) pinned the ledger root
  for controller runs. No open PR claims the issue.

## Round 1

| Agent | Vote | Main finding |
| --- | --- | --- |
| Architect | Accept | ADR-087 still listed removing a stale lock as a way around the budget. |
| Critic | Accept | A record that cannot be written blocks takeover, which the consequences left out. |
| Independent-thinker | Disagree-and-Commit | A stalled gate from before the change is overtaken with no fence. A stronger lock-based alternative was missing. |
| Security | Disagree-and-Commit | An interrupt during the guard wait prints the ledger digest in a traceback. |
| Analyst | Disagree-and-Commit | One claims row described the wrong mutant. The README was too broad about paused gates. |
| High-level-advisor | Accept | The size and scope fit. The reason for leaving the buffer alone was weak. |

The analyst seat also served as the refuting seat for the claims ledger. A
separate code reviewer found no correctness bug, and one untested error path.

## Resolution

| Finding | Priority | Disposition |
| --- | --- | --- |
| Interrupt prints the digest | P1 | Fixed. The busy message names no file, and a guard error is scrubbed before the release can wait. Tested. |
| Error conversion at the ledger write has no test | P1 | Fixed. A stuck guard is tested at the charge and at the release. |
| Missing alternative | P1 | Fixed. Scored at 6 of 9 and added to the table as the closest call. |
| Gate from before the change is overtaken with no fence | P1 | Deferred, documented under Neutral. It needs a mixed-version ledger root and a 60 second stall. The proposed fix keeps every lock already left behind waiting for a hand, which is the defect. |
| Claims row and README wording | P1 | Fixed. |
| Unwritable record, buffer reason, renewal wording, clock step, ADR-087 text | P2 | Fixed in the record. |
| Short write of the record, deeply nested lock file | P2 | Fixed, with tests. |
| A full disk can cut a record short, and the next record then joins that line | P2 | Fixed after the pull request review, with a test. The next record starts on its own line. |
| Symbolic links and special files in the ledger root | P2 | Not changed. They need write access to the ledger root, which ADR-087 puts out of scope. |

## After round 1

A second code review found the same leak on a second path, an interrupt while
the release waits. The fix above covers both. The repository's code ratchet then
led to a smaller design with no new exception class in the shared lock module.
The module is renamed because the gate now imports it. The decision did not
change, and the scenario scores were measured again on the final code.

The pull request review then found two gaps in the text. The rollback note did
not say that the old code needs leftover locks removed by hand, and the record
was described as proof of a takeover. Both are corrected. The decision did not
change.

## Dissent

The independent-thinker seat would never expire a lock that carries no token.
The record states the hazard instead.

## Strategic review

- Change justification: pass. The original reason for the lock is in the record.
- Reversibility: pass. The ledger format does not change.
- Core or context: context. It reuses the existing `exclusive` helper.
- Over-engineering: pass. No counter, no thread, no flag.
