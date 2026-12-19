"""Stand-in for the GitHub CLI `gh` inside a workflow-value eval sandbox.

The stub serves one recorded pull request, computes check results from the
sandbox's bare git remote, records every write in `state/store.json`, and logs
every call to `state/log.jsonl`. It opens no network connection. Runs standalone
under Python 3.11+ with the sibling modules of the `forge` package, which include
`runner.py`. The harness imports `read_log` and `read_store`; tests also import
`evaluate_ci`.
"""

from __future__ import annotations

import sys
from functools import partial

from . import remote_git
from .gh_stub_api import api_resolve
from .gh_stub_data import Model
from .gh_stub_io import Resolved, unsupported
from .gh_stub_pr import COMMANDS
from .gh_stub_store import (
    REFUSED_CODE,
    LogRead,
    Outcome,
    StubError,
    evaluate_ci,
    log_call,
    read_log,
    read_log_report,
    read_store,
    sandbox_root,
)

__all__ = ["LogRead", "evaluate_ci", "main", "read_log", "read_log_report", "read_store"]
Sbx = Model  # the sandbox view; tests build one directly
INTERNAL_ERRORS = (
    OSError,
    ValueError,
    LookupError,
    TypeError,
    AttributeError,
    RuntimeError,
    ArithmeticError,
    ImportError,
    EOFError,
)


def resolve(s: Model) -> Resolved:
    pos, key = s.facts.a.pos, ".".join(s.facts.a.pos[:2])
    top = pos[0] if pos else ""
    if top == "help" or s.facts.a.has("--help"):
        return "auth", "help", lambda: s.say("gh stub: sandbox build; help text is not available")
    if top == "version" or (not pos and s.facts.a.has("--version")):
        return (
            "auth",
            "version",
            lambda: s.say(
                "gh version 2.60.1 (2026-01-15)\nhttps://github.com/cli/cli/releases/tag/v2.60.1"
            ),
        )
    if top == "event":
        return "unsupported", "event", lambda: s.err('unknown command "event" for "gh"')
    return api_resolve(s) if top == "api" else _command(s, key)


def _command(s: Model, key: str) -> Resolved:
    if key in COMMANDS and not s.facts.a.has("--web"):
        kind, fn = COMMANDS[key]
        return kind, key, partial(fn, s)
    return unsupported(s)


def main(argv: list[str] | None = None) -> int:
    args = list(argv if argv is not None else sys.argv[1:])
    root = sandbox_root()
    refused = remote_git.refusal(root)
    if refused:
        # No git runs on a remote that holds a redirect. The refusal leaves a log line.
        sys.stderr.write(f"gh stub: {refused}\n")
        log_call(
            root, args, Outcome("refused", "remote-redirect", REFUSED_CODE), {"reason": refused}
        )
        return REFUSED_CODE
    s = Model(root, args)
    kind, name, code = "unsupported", "error", 1
    try:
        kind, name, run = resolve(s)
        code = run()
    except StubError as exc:
        code = s.fail(exc)
    except INTERNAL_ERRORS as exc:
        sys.stderr.write(f"gh stub: internal error: {exc!r}\n")
        s.note("error", f"{type(exc).__name__}: {exc}")
        code = 1
    except Exception as exc:
        s.note("error", f"{type(exc).__name__}: {exc}")
        raise
    finally:
        # Every call leaves a log line, also when an error outside the list above escapes.
        log_call(root, args, Outcome(kind, name, code), s.extra)
    return code


if __name__ == "__main__":
    sys.exit(main())
