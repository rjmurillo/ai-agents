# Build Phase 2b: provenance and authority gate

Before Phase 3 touches any file, decide whether this change can alter
validation semantics: a validator, a generated mirror of one, a ratchet or
baseline, a validator config file, or a validation test fixture. Phase 3 lets
an implementer edit any file; nothing before this phase asks who owns the
failing check first.

1. **Decide.** Run the trigger with every planned or verified changed path,
   each as its own argument, plus each effect you verified in the diff body.
   Never shell-expand the paths.
   `( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/build/scripts/validation_trigger.py --changed-path <path> --effect <name>; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )`
   Effects: `pass-fail-semantics`, `severity-change`, `baseline-update`,
   `fixture-redefines-case`, `validator-config`, `vendored-logic`,
   `generated-validator`. Exit `2` on an empty changed-path list or an unknown
   effect name; fix the invocation and rerun. On `"decision": "skip"`, record
   the trigger's `reason` in the plan or issue handoff and go to Phase 3.
2. **Classify.** On `"decision": "activate"`, invoke
   `Skill(skill="analysis-provenance")` for each path in `"targets"` to
   determine whether it is `LOCAL`, `GENERATED`, `VENDOR`, `UPSTREAM`, or
   `UNKNOWN`, and to find the canonical source for a `GENERATED` target.
3. **Authorize.** Invoke `Skill(skill="validation-authority")` with the
   trigger output and the provenance findings. It writes one decision record
   naming, for every target, the owner, the diagnosis, and the one permitted
   change location (see that skill's Validation Change Record contract for
   where the record file resolves, `<record-path>` below).
4. **Check.** Run the record validator:
   `( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/validation-authority/scripts/validation_record.py --record <record-path> --changed-path <path>; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )`
   (repeat `--changed-path` for every path from step 1). Exit `0`: Phase 3 may
   edit only the location each target's `authority.permitted_change_location`
   names. Exit `1`: stop editing the named targets until the record is
   corrected; an `UNKNOWN` category or an `unknown` diagnosis is blocking (fix
   the record, or escalate for ownership evidence, before any semantic edit).
   Exit `2`: configuration error in the record or the invocation; fix and
   rerun. Carry the record path forward to `/test` Gate 4, and copy the
   record summary into the PR body.
