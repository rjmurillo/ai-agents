# Ship extension points

## Extension Points

- **Another VCS host.** Mode Detection's `case` and each check's host branch are
  the only host-aware parts; the marker and security checks are host-agnostic.
- **New pre-flight check.** Add it to the numbered list, to the report block, and
  to the Verification list together, so it cannot run unreported.
- **Different review proof.** Check 3 accepts a marker commit in owner mode and
  an attestation in contributor mode. A project with a different proof swaps
  those two branches and nothing else.
