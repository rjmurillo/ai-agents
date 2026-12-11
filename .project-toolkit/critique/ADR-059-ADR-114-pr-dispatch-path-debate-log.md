# ADR-059 and ADR-114 citation review

## Scope

The dispatch migration ahead of PR #8106 moves the review config from
`pr-comment-responder` to `pr`. This review covers the citation updates and
the shifted test range in ADR-059.

## Reviewer evidence

- Architect verified the Copilot map at line 30, the config-only exit table
  at lines 103 through 109, and the boundary assertions in the relocated
  test range. The cited lines support the same ADR-059 decisions.
- Critic checked the ADR-114 path through the install link and the reader
  in `test_pr_merge_ready.py`. The base and relocated config have the same
  two advisory entries. The ADR's dated notes describe earlier states.

## Verdict

The architect and critic voted Accept for both citation changes.
