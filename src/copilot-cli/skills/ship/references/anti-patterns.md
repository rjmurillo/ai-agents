# Ship anti-patterns

## Anti-Patterns

| Avoid | Why | Instead |
|-------|-----|---------|
| Treating a failed PR query as no PR | A network or auth failure then reads as `pr=none`, and the run ships against a PR it never checked | Only set `pr=none` on the documented no-PR message; stop on any other non-zero exit |
| Gating on CI when `pr=none` | The gate stops the run before the step that creates the first PR, so the branch can never leave that state | Record `Pipeline: DEFERRED` and discharge it in step 4 |
| Invoking pipeline-validator from ship | On GitHub its first step runs `az repos pr list` and fails; on ADO, check 1 evaluates build policies instead | GitHub: check CI with `get_pr_checks.py`. ADO: use the build-policy step in check 1 |
| Gating an ADO branch with `pr=none` on policies or a branch build | No PR means no policy evaluation, so the first PR never opens | Record `Pipeline: DEFERRED`; discharge it in step 4 |
| Reporting a bare `Pipeline: DEFERRED` as finished | The deferral is the promise, not the result; a finished report carrying it never checked CI | Discharge it, or report `DEFERRED->FAIL` |
| Reading exit code 0 alone as CI green | A PR with no checks exits 0 with `AllPassing: false` | Require both exit 0 and `Data.AllPassing == true` |
| Writing a review marker onto a shared branch | Pollutes the owner's PR with a foreign workflow artifact | In contributor mode, attest without committing |
| Committing to clear a dirty tree at check 3 | The marker then binds a tip nobody reviewed | Commit, re-run review, then re-run ship |
