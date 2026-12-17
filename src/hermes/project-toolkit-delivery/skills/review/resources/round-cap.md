# Round cap: claim record, canonical source, and divergence

The self-audit round cap in `SKILL.md` (Convergence contract) mirrors a canonical script.

Modeled on `check_pr_round_cap.py` in the github skill (exit `0` = ACT, `1` = ESCALATE; defaults 5 rounds, 4.0 hours).

**Stricter/looser/different than canonical**: same on rounds (5). Looser on time (no hours cap). Different in kind: canonical only gates `ACT`/`ESCALATE`; round 5 here can ship `PASS` or start one fresh invocation. Persistence differs: the round count stays in-invocation tracking by the caller, but the one fresh invocation per brief is a stored record, because a caller that loses its context cannot tell from memory whether it used it. The record is a file in the clone, not the canonical PR-comment marker, because `/review` can run before a PR exists.

## Claim record

Before you start the fresh invocation, run `claim_fresh_invocation.py claim`, which ships beside this skill's other scripts. It creates `review-fresh/<sha256 of the key>` in the git common directory with an exclusive create, so exactly one caller per brief gets exit `0`. Linked worktrees of one clone share that directory, so they share the record. The script starts no child process.

| Exit | Meaning | Next step |
|------|---------|-----------|
| `0` | This call recorded the fresh invocation. | Start it. |
| `1` | The brief already used its fresh invocation. | Escalate with every open finding. |
| `2` | Not inside a git repository, or no key (detached HEAD, or a reftable repository). | Escalate. Never invent a key to get exit `0`. |
| `3` | The record could not be read or written; its state is unknown. | Escalate. Never start a fresh invocation on an unknown record. |

The key defaults to the current branch. Pass `--key` only when the brief itself names a key at its start, and pass that same value on every claim for the brief's whole life. A key made up after exit `2` defeats the record.

Known limits: the record is local to one clone. A fresh clone has no record, so a claim there exits `0` again (fails open). A brief that moves to another branch, or to a new worktree on a new branch, gets a new default key, so a claim there also exits `0` again (fails open); a brief that may change branch names a `--key` at its start. A branch name reused for a new brief inherits the old record (fails closed). A claim that exits `0` and is followed by a crash before the fresh invocation starts also uses the one invocation. `claim_fresh_invocation.py reset` deletes the record. Only a human checkpoint runs `reset`; a caller never resets its own claim to start another invocation. The record defends against lost context, not against a caller that breaks this rule: `reset` has no guard and leaves no trace, the same trust level as the `Reviewed-By` marker.
