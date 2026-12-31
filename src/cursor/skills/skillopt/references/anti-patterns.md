# Anti-patterns

Read this before you author patches or report a result.

| Avoid | Why | Instead |
|-------|-----|---------|
| Editing the target by hand | The gate never sees the edit | Route every candidate edit through `apply` |
| Promoting on a higher aggregate score | It can hide a lost behavior | Use `pair-gate` |
| Reflecting on `sel` tasks | That trains on the test set | Reflect on `train` only |
| Treating a correction as a defect | Corrections are weak signals | Confirm in the target and two sessions |
| Calling an accepted candidate installed | Acceptance is not deployment | Report `ACCEPTED_NOT_DEPLOYED` until promoted |
