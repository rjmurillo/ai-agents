# Before promotion

`ACCEPT_PARETO` is necessary, not sufficient:

1. **Training review.** Run `pair-gate --split train` and read its
   `regressions`. A lost training pass on a load-bearing verifier blocks
   promotion. If fixing it changes the candidate, freeze a fresh `sel` set.
2. **Null control** for nondeterministic scorers. It runs at baseline and
   feeds the step 7 gate. Set `"scorer": "nondeterministic"` in the manifest;
   `pair-gate` on `sel` then exits 2 without `--null-results`. Rerun the
   byte-identical incumbent (confirm with
   `skillopt.py hash target.md --expect <sha256>`, exit 1 on `MISMATCH`) into
   `null_results.json`, then pass `--null-results null_results.json
   --incumbent-sha256 <sha> --null-sha256 <sha>` to `pair-gate`, using the
   digests `hash` printed for the incumbent and for the file the null run
   used. Both are required, and a mismatch exits 2. A gain the no-op also
   produced is noise; if no genuine gain remains the verdict is
   `REJECT_NULL_CONTROL`.
3. **Evidence.** Keep incumbent, candidate, patches, every results file, the
   pair report, hashes, `rejected.jsonl`, and one line of evidence per task.
   `skillopt.py report` lays out the evidence, benchmark spread, and case
   signals (`references/eval-set-format.md`, Run report). It explains, never gates.
   Act on a signal with `references/eval-authoring.md`.
