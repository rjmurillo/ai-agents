# ADR-133 claims ledger

Checked 2026-12-25 against base `6aac6294aa` and the branch working tree.

| Claim | Kind | Check | Result |
| --- | --- | --- | --- |
| The base lock passes 2 of 9 fault scenarios. | Count | `uv run pytest tests/eval/test_ledger_lock_faults.py` with the scripts at `6aac6294aa` | 7 failed, 2 passed. VERIFIED |
| The lease passes 9 of 9. | Count | Same command on the branch | 9 passed. VERIFIED |
| On the base, two gates compare and the ledger records one. | Behavior | `test_a_hand_cleared_lock_does_not_buy_a_free_consultation` on the base | `assert 2 == 1`. VERIFIED |
| On the base, two reports print the test group's score. | Behavior | `test_a_hand_cleared_lock_does_not_reveal_the_test_group_twice` on the base | `assert 2 == 1`. VERIFIED |
| On the base, a late release deletes the new holder's lock. | Behavior | `test_a_stale_release_leaves_the_new_holder_locked` on the base | Failed. VERIFIED |
| Expiry with no fence passes 4 of 9. | Count | Scenario file in a scratch copy where `fenced` only yields and `release` always unlinks | 5 failed, 4 passed. VERIFIED |
| An operating-system lock held for the whole gate passes 4 of 9. | Count | Scenario file in a scratch copy where `acquire` wraps `exclusive` | 5 failed, 4 passed. One failure is the control that expects a killed holder's fresh lock to refuse, which this design releases at once. VERIFIED |
| That lock with an inode check at the ledger write passes 6 of 9. | Count | Same copy, with `fenced` comparing the lock file's inode | 3 failed, 6 passed: the takeover record, the overtaken paused gate, and the fresh-lock control. VERIFIED |
| A stopped process resumes after a takeover and charges nothing. | Behavior | Real `SIGSTOP`, 61 seconds, second gate, `SIGCONT` | Second gate compared. The stopped gate exited 2. The ledger holds 1. VERIFIED |
| Each lease rule has a test that fails without it. | Behavior | Thirteen single-rule mutants of the lease, its two call sites, and the digest scrub | 13 of 13 killed, unmutated control passes. VERIFIED |
| `_ledger_held` arrived in `98caa0e54d`. | Path | `git log -S'def _ledger_held' -- scripts/eval/optimize-artifact.py` | 2026-07-27, #3430. VERIFIED |
| `_controller_lock.py`, now `controller_lock.py`, arrived in `37a1d28e55`. | Path | `git log --diff-filter=A -- scripts/eval/_controller_lock.py` | 2026-11-27, #7784. VERIFIED |
| The controller compares the ledger directory around scoring, not around a gate. | Behavior | Read `_check_score_state` and its caller in `scripts/eval/eval_controller.py` | The digest is taken before the scorer runs and compared after it. VERIFIED |
| The lease behaves the same on Windows. | Behavior | No Windows host here | NOT RUN locally |
| The guard holds on a network filesystem. | Behavior | No such mount here | NOT RUN. The record states the dependency |
