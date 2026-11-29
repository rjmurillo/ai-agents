# Efficiency and scalar gates

- Cost, latency, or token claim at the ceiling: when the incumbent passes
     every `sel` task and the claim is a gain declared in the frozen manifest
     before authoring, run `skillopt.py efficiency-gate --eval eval.json
     --incumbent-results incumbent_results.json --candidate-results
     candidate_results.json --measurements measurements.json`. Read
     `references/eval-set-format.md` (Efficiency measurements, Efficiency
     gate) first. It never replaces `pair-gate` for a claim of better behavior.

Use `pair-gate` as the acceptance decision. Scalar `gate --candidate X
--incumbent Y` (exit 0 `ACCEPT`, exit 1 `REJECT`, ties reject) is only for a
single-objective experiment declared before the candidate existed. A resource
objective such as context reduction may be one `sel` task with
`"kind": "resource"`, declared before candidate creation. It cannot offset a
semantic regression, because `pair-gate` rejects any regression.
