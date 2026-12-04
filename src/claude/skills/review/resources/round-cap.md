# Round cap: claim record, canonical source, and divergence

The self-audit round cap in `SKILL.md` (Convergence contract) mirrors a canonical script.

Modeled on `check_pr_round_cap.py` in the github skill (exit `0` = ACT, `1` = ESCALATE; defaults 5 rounds, 4.0 hours).

**Stricter/looser/different than canonical**: same on rounds (5). Looser on time (no hours cap). Different in kind: canonical only gates `ACT`/`ESCALATE`; round 5 here can ship `PASS` or start one fresh invocation. Persistence differs: the round count stays in-invocation tracking by the caller, but the one fresh invocation per brief is a stored record, because a caller that loses its context cannot tell from memory whether it used it. The record is a git ref, not the canonical PR-comment marker, because `/review` can run before a PR exists.

## Claim record

Before you start the fresh invocation, run `claim_fresh_invocation.py claim` (same `scripts/` directory as the other review scripts). It creates `refs/review-fresh/<sha256 of the key>` only when that ref does not exist, so exactly one caller per brief gets exit `0`. Linked worktrees of one clone share the record.

| Exit | Meaning | Next step |
|------|---------|-----------|
| `0` | This call recorded the fresh invocation. | Start it. |
| `1` | The brief already used its fresh invocation. | Escalate with every open finding. |
| `2` | Not a git repository, or no key (detached HEAD). | Escalate. Never invent a key to get exit `0`. |
| `3` | git failed; the record state is unknown. | Escalate. Never start a fresh invocation on an unknown record. |

The key defaults to the current branch. Pass `--key` only when the brief itself names a key at its start, and pass that same value on every claim for the brief's whole life. A key made up after exit `2` defeats the record.

Known limit: the record is local to one clone. A fresh clone does not see it, and a branch name reused for a new brief inherits the old record. `claim_fresh_invocation.py reset` deletes it. Only a human checkpoint runs `reset`; a caller never resets its own claim to start another invocation. The record defends against lost context, not against a caller that breaks this rule: `reset` has no guard and leaves no reflog entry, the same trust level as the `Reviewed-By` marker.
