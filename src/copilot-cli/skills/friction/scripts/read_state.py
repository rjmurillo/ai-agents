"""Read a friction issue's state from native GitHub fields only.

State comes from labels and the issue-dependency relationships. This module
never reads comments or the body: a comment is history, never the record.

Importable: ``issue_state(labels, blocked_by_open, closed=False) -> State``. CLI: ``--issue N``
prints ``{"state": ..., "blocked_by": [...], "labels": [...]}``.
Exit codes (ADR-035): 0 ok, 1 invalid input, 2 config, 3 external.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import NamedTuple

# The installed skill is flat, so the siblings import by bare name from this directory.
# A CLI run already has it first on sys.path. A module import does not, so add it for the
# imports only: importing this module must leave sys.path as it found it.
_HERE = str(Path(__file__).resolve().parent)
sys.path.insert(0, _HERE)
try:
    from gh_runner import (
        GithubScriptError,
        Relation,
        Runner,
        default_runner,
        parse_args,
        read_context,
        read_relationships,
    )
finally:
    sys.path.remove(_HERE)

EXIT_OK = 0
EXIT_INVALID = 1

# Precedence order: "closed" first, then "blocked", then the first matching label.
LABEL_STATES = (
    ("friction:unmeasured", "unmeasured"),
    ("friction:needs-format", "needs-format"),
    ("friction:attempted", "attempted"),
    ("friction:below-threshold", "below-threshold"),
)
STATE_CLOSED = "closed"
STATE_BLOCKED = "blocked"
STATE_OPEN = "open"
OPEN_STATE = "OPEN"
CLOSED_STATE = "CLOSED"


class State(NamedTuple):
    state: str
    blocked_by: list[int]
    labels: list[str]


def issue_state(labels: list[str], blocked_by_open: list[int], *, closed: bool = False) -> State:
    """Compute the state: closed, blocked, unmeasured, needs-format, attempted, below-threshold, open.

    A closed issue reports ``closed`` whatever its labels or blockers say. The open
    blockers list is empty then: it names blockers only for the ``blocked`` state.

    Returns:
        The state name with the open blockers and the labels it was computed from.
    """
    if closed:
        return State(STATE_CLOSED, [], list(labels))
    if blocked_by_open:
        return State(STATE_BLOCKED, list(blocked_by_open), list(labels))
    present = set(labels)
    matched = [state for label, state in LABEL_STATES if label in present]
    return State(matched[0] if matched else STATE_OPEN, [], list(labels))


def open_blockers(blocked_by: list[Relation]) -> list[int]:
    """Pick the numbers of the blocked-by issues whose state is OPEN.

    Returns:
        Issue numbers, in the order GitHub listed them.
    """
    return [node.number for node in blocked_by if node.state == OPEN_STATE]


def read_issue_state(runner: Runner, issue: int, scope: list[str]) -> State:
    """Read labels and relationships through ``runner`` and compute the state.

    Returns:
        The issue's state.
    """
    target = ["--issue", str(issue), *scope]
    context = read_context(runner, target)
    relationships = read_relationships(runner, target)
    return issue_state(
        context.labels,
        open_blockers(relationships.blocked_by),
        closed=context.state.upper() == CLOSED_STATE,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Read a friction issue's state from labels and relationships."
    )
    parser.add_argument("--issue", type=int, required=True, help="Issue number")
    parser.add_argument("--owner", default="", help="Repository owner")
    parser.add_argument("--repo", default="", help="Repository name")
    return parser


def _scope(owner: str, repo: str) -> list[str]:
    return [*(["--owner", owner] if owner else []), *(["--repo", repo] if repo else [])]


def _read_and_print(runner: Runner, args: argparse.Namespace) -> int:
    try:
        state = read_issue_state(runner, args.issue, _scope(args.owner, args.repo))
    except GithubScriptError as exc:
        print(str(exc), file=sys.stderr)
        return int(exc.code)
    print(json.dumps(state._asdict()))
    return EXIT_OK


def main(argv: list[str] | None = None, runner: Runner = default_runner) -> int:
    args: argparse.Namespace | int = parse_args(build_parser(), argv)
    if isinstance(args, int):
        return args
    if args.issue <= 0:
        print("--issue must be a positive integer", file=sys.stderr)
        return EXIT_INVALID
    return _read_and_print(runner, args)


if __name__ == "__main__":
    sys.exit(main())
