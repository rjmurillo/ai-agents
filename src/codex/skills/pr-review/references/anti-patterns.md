# Anti-patterns

## Anti-Patterns

| Avoid | Why | Instead |
|-------|-----|---------|
| Re-running the gate after a FAIL | The verifier is deterministic, so the loop produces the same wrong answer and burns the reviewer's attention; this is the iteration paradox | Read the failing criterion, fix the underlying cause, then run the gate once more |
| Replying to a thread and calling it resolved | A reply leaves the thread open, so the count never reaches zero and the next reviewer re-reads what was already answered | Use `add_thread_reply_resolve`, or a `resolve_thread` call after the reply |
| Trusting one zero-unresolved reading | A bot scan lands 30 to 120 seconds after your push and reopens the count, which produces a false "0 unresolved" reading | Run `wait_for_settled_zero` and let it confirm three consecutive readings |
| Turning a 403 into a PR verdict | The transport is refused for the whole session, so every script fails for a reason that has nothing to do with the diff under review | Branch on the Step 0 verdict and say the transport is why |
| Passing `--approve-untrusted-config` to get past a halt | The halt means PR content rewrote the config or a file it names, which is the CWE-829 case the boundary exists for | Surface the diff to a human and stop |
| Taking a flag value from the PR's diff | A PR that can choose `--trusted-ref` chooses its own trust anchor | Take these values from the operator only |
| Fixing threads one at a time when they share a gist | One shared framing error produces N threads, and N per-file patches leave the framing wrong | Patch the shared source the cluster names, push, then re-cluster |
