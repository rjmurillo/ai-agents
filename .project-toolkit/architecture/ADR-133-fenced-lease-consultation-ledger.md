---
id: ADR-133
status: accepted
date: 2026-12-25
decision-makers: [rjmurillo]
supersedes: []
superseded-by: null
explainer: null
implemented: true
review-by: null
---

# ADR-133: A Fenced Lease on the Consultation Ledger

## Status

Accepted. The [review panel](../critique/ADR-133-debate-log.md) closed on
2026-12-25 with three accepts, three disagree-and-commits, and no block. This
record discharges Open Requirement 11 of
[ADR-087](ADR-087-held-out-validated-improvement.md), which asked for it
(issue #7688, 2026-11-26).

## Context

ADR-087 bounds how often an edit may be compared with a held-out group. The
count lives in a ledger, and `optimize-artifact.py` reads, compares, and
rewrites that ledger under a lock file created with `O_EXCL`.

A gate killed while it holds the lock leaves the file behind. Every later gate
on that group then exits 2 until someone removes the file. Nothing records the
removal, and the process that removes it is the one the budget constrains.

Removing it is also unsafe. If the holder was paused rather than dead, both
gates hold the ledger. Measured by `tests/eval/test_ledger_lock_faults.py` with
the scripts at `6aac6294aa` (2026-12-25):

- Two gates each compared the held-out group, and the ledger recorded one
  consultation.
- Two reports each printed the test group's score, which ADR-087 allows once.
- A paused holder that finished later deleted the new holder's lock.

An expiry alone makes this automatic instead of manual. ADR-087 says so and
asks for renewal plus a token checked at the ledger write.

## Decision

The ledger lock is a lease, in `scripts/eval/ledger_lease.py`.

1. **The lock names its holder.** The lock file carries the holder's pid and a
   random token. The holder keeps the token in memory.
2. **It expires.** A lock whose modification time is more than 60 seconds from
   now may be taken over. A lock with no readable token, such as the bare pid
   the old lock wrote, expires the same way.
3. **The ledger write renews it.** The gate has 60 seconds from taking the lock
   to reach the charge, and the lock stays live for 60 seconds after it.
4. **The ledger write is fenced.** The write happens only if the lock file still
   carries the holder's token. Otherwise the command exits 2 with a JSON error,
   before the charge and before the held-out group is scored.
5. **The check and the write are one step.** Every operation on the lock file
   runs under an operating-system lock on a sibling `.guard` file, reusing
   `exclusive` from `controller_lock.py`. A fenced write keeps the guard until
   the ledger is replaced. The system drops the guard when its process dies.
6. **A takeover is recorded first.** One JSON line in a sibling
   `.takeovers.jsonl` file names both holders and the idle time. If that append
   fails, the takeover does not happen.
7. **Release checks the token.** A holder that lost the lease removes nothing.

The token is compared for equality. A classic fencing token is an increasing
number, because the protected resource remembers only the highest one it saw.
Here the lock file itself is read inside the same guarded step as the write, so
there is no older value to order against and no counter to persist.

The rejection buffer keeps the old lock. Issue #7688 (2026-11-26) names the
ledger, and a buffer race loses a rejection entry, not a consultation.

## Prior Art Investigation

- **What exists.** `_ledger_held` and its `O_EXCL` lock arrived in `98caa0e54d`
  (2026-07-27, PR #3430).
- **Why.** Two gates started together each read the same count and spent one
  consultation between them. The lock was `O_EXCL` because `fcntl` is POSIX
  only, and a stale lock was reported because guessing that a holder is gone
  makes a lock advisory.
- **What changed.** `37a1d28e55` (2026-11-27, PR #7784) added `exclusive`, an
  operating-system lock with POSIX and Windows branches. The portability reason
  is gone. The advisory concern stands, and the fence answers it: a wrong guess
  costs the paused gate a refusal, not an uncharged consultation.

## Rationale

### Alternatives Considered

The score is how many of the nine scenarios in `test_ledger_lock_faults.py`
pass, measured 2026-12-25. Two of the nine are controls that the old lock
passes.

| Alternative | Score | Pros | Cons | Why Not Chosen |
|-------------|-------|------|------|----------------|
| Keep the `O_EXCL` lock | 2/9 | No change | Needs a hand; the hand can buy a free consultation | It is the defect |
| Expiry with no fence | 4/9 | Small | A paused holder writes after a takeover | It automates the free consultation |
| Operating-system lock held for the whole gate | 4/9 | Smallest; a killed holder blocks nobody for even a second | A stopped holder blocks every gate, and clearing its file reopens the race | Removing the file still buys a free consultation |
| The same lock, with the file checked at the ledger write | 6/9 | No clock; no guard file; a killed holder blocks nobody; clearing by hand is safe except in a short window between the check and the write | A stopped or hung holder blocks every gate until someone acts | It has no expiry, which ADR-087 and issue #7688 (2026-11-26) require |
| Lease, renewal, fence | 9/9 | Covers killed, paused, racing, and hand-cleared holders | A guard file and a record file per group; up to 60 seconds of waiting | Chosen |

The fourth row is the closest call. Two of its three misses follow from having
no expiry: a stopped gate is never overtaken, and there is no takeover to
record. The third is the control that expects a killed gate's fresh lock to
refuse, which that design releases at once. It is the better design if the
expiry requirement is ever dropped.

A background thread that renews the lease was also considered. It would keep a
gate alive through a read longer than 60 seconds. It would also keep a hung
gate's lease alive forever, which is the state this record removes.

### Trade-offs

Correctness never depends on the clock or on the 60 seconds. They decide only
who waits and who is refused. That is why the number is a constant and not a
flag: a caller has no reason to tune it.

## Consequences

### Positive

- A killed gate delays the next one by 60 seconds, with no hand. A clock set
  back during that time can double the wait.
- Each comparison is charged once, even when someone deletes the lock file.
- Every takeover writes a record first. The record names an attempt: a process
  that dies right after the append took nothing. It is a log for people, not
  synced to disk, so a host crash can lose it. No charge depends on it.

### Negative

- Each held-out group that has been gated keeps a `.guard` file, and a
  `.takeovers.jsonl` file after its first takeover.
- A gate that needs more than 60 seconds to read its results can lose the lease.
  It is refused, charged nothing, and must run again.
- A record file that cannot be written blocks takeover until someone repairs it.
- A killed `buffer-add` still leaves a lock that needs a hand.
- A process stopped inside a guarded step blocks other gates on that group
  until it resumes or dies. They exit 2 after 5 seconds.
- A platform with neither `fcntl` nor `msvcrt` can no longer run the gate.

### Neutral

- **This is not a boundary against the caller.** A same-user process can still
  edit the ledger, delete the guard or the record, or move the ledger root.
  ADR-087 Open Requirement 1 and Open Requirement 10 own that.
- A gate from before this change has no fence. If it stalls for 60 seconds, a
  new gate takes over, and both compare for one charge. Do not run both versions
  against one ledger root. Refusing to expire the old lock format would close
  this, but every lock already left behind would then still need a hand.
- On a network filesystem the guard is as good as that filesystem's locks.

## Impact on Dependent Components

| Component | Dependency Type | Required Update | Risk |
|-----------|----------------|-----------------|------|
| `scripts/eval/optimize-artifact.py` `gate` and `report` | Direct | Write the ledger inside `lease.fenced()` | Low |
| `scripts/eval/controller_lock.py` | Direct | Renamed from `_controller_lock.py`, because the gate now uses it too. No other change | Low |
| `scripts/eval/eval_controller.py` | Indirect | None. It compares the ledger directory around scoring, not around a gate | Low |
| `scripts/eval/README.md` | Direct | Describe expiry instead of clearing by hand | Low |

## Implementation Notes

To roll back, stop every gate and report on the ledger root, then revert the
change. The ledger format does not change, and the old code ignores the guard
and record files. The old code never expires a lock, so remove by hand any
`.lock` file that a killed gate left behind.

## Related Decisions

- [ADR-087](ADR-087-held-out-validated-improvement.md): Decision Requirement 3
  and Open Requirement 11.

## References

- Issue #7688 (2026-11-26).
- [Claims ledger](../critique/ADR-133-claims-ledger.md) and
  [debate log](../critique/ADR-133-debate-log.md).
