"""The filing gate for a friction issue.

Order: validate the body (exit 1, create nothing, when invalid), create the
issue through the github skill's ``new_issue.py`` with the validated text, so the
filed body is the body that passed, apply the given labels plus
the labels the validator requires with ``set_issue_labels.py``, set each native
relationship, then read the relationships back. A label or relationship step
that fails after the issue exists exits 1 and prints the created number, so the
caller repairs that issue and does not file it again.

The labels do not go through ``new_issue.py``: it adds them with ``gh issue
edit``, which fails for a label the repository lacks, such as the first
``friction:unmeasured``. ``set_issue_labels.py`` creates a missing label.

Every filing names its milestone with ``--milestone``. A missing or blank value is a usage
error before any call. The value goes to ``new_issue.py``, which checks the milestone exists
before it creates anything, so an unknown milestone exits 3 with no issue created. This
script holds no milestone list: the GitHub lookup is the authority.

Blockers and parents go in native relationships, never in the body or a comment.
Exit codes (ADR-035): 0 ok, 1 invalid, or the issue exists but a label or relationship
is missing, 2 config, 3 external (nothing created). A ``new_issue.py`` failure whose envelope
names a created issue (``Data.issue_number``, or a timed-out create's ``Data.existing_issue``,
reported with ``"uncertain": true``) also exits 1 and prints that number.

Assumption: ``new_issue.py`` requires ``--source`` and, for ``--source agent``,
Step 0 evidence. Its own ``--blocked-by`` is Step 0 prose, so this gate never
forwards its numeric ``--blocked-by``. When the body has no ``## Step 0``
section, the gate passes the fixed answers below.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

# The installed skill is flat, so the siblings import by bare name from this directory.
# A CLI run already has it first on sys.path. A module import does not, so add it for the
# imports only: importing this module must leave sys.path as it found it.
_HERE = str(Path(__file__).resolve().parent)
sys.path.insert(0, _HERE)
try:
    from gh_runner import (
        PLUGIN_ROOT,
        GithubScriptError,
        Runner,
        call_json,
        create_issue,
        default_runner,
        parse_args,
        read_relationships,
        set_labels,
    )
    from validate_issue import validate
finally:
    sys.path.remove(_HERE)

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_INVALID = 1

STEP0_Q3 = "Agents that hit this friction repeat the measured cost on every run until it is fixed."
STEP0_Q5 = "The Measured cost and Evidence sections of this issue."
_STEP0_HEADING = re.compile(r"^[ \t]{0,3}##[ \t]+Step 0(?![.\w])", re.MULTILINE | re.IGNORECASE)


def _issue_number(text: str) -> int:
    """Parse an issue number for argparse, so a bad one is a usage error before any create.

    Returns:
        The number, 1 or more.

    Raises:
        argparse.ArgumentTypeError: ``text`` is not a whole number of 1 or more.
    """
    try:
        number = int(text)
    except ValueError:
        number = 0
    if number < 1:
        message = f"issue number must be a whole number of 1 or more, got {text!r}"
        raise argparse.ArgumentTypeError(message)
    return number


def _milestone_title(text: str) -> str:
    """Parse a milestone title for argparse, so a blank one is a usage error before any create.

    Returns:
        The title with surrounding whitespace removed.

    Raises:
        argparse.ArgumentTypeError: ``text`` is empty or only whitespace.
    """
    title = text.strip()
    if not title:
        message = "milestone must name a GitHub milestone, got a blank value"
        raise argparse.ArgumentTypeError(message)
    return title


def _scope(args: argparse.Namespace) -> list[str]:
    owner = ["--owner", args.owner] if args.owner else []
    return [*owner, *(["--repo", args.repo] if args.repo else [])]


def _create_args(args: argparse.Namespace, body: str) -> list[str]:
    # The validated text itself goes to new_issue.py, never the path: it would read the file
    # again, and a writer that changed it between the two reads could slip in an unchecked body.
    # The joined form keeps a body that starts with "-" from reading as an option.
    command = ["--title", args.title, f"--body={body}", "--source", args.source]
    command += ["--milestone", args.milestone]
    if not _STEP0_HEADING.search(body):
        command += ["--blocked-by", STEP0_Q3, "--signal", STEP0_Q5]
    return command + _scope(args)


def _link(runner: Runner, args: argparse.Namespace, number: int) -> None:
    """Set each requested native relationship on the new issue."""
    wanted = [("blocked-by", n) for n in args.blocked_by]
    wanted += [("parent", args.parent)] if args.parent else []
    for relation, target in wanted:
        link = ["--issue", str(number), "--relation", relation, "--target", str(target)]
        call_json(runner, "set_issue_relationship.py", [*link, *_scope(args)])


def missing_relations(runner: Runner, args: argparse.Namespace, number: int) -> list[str]:
    """Read the relationships back and name each requested one that is absent.

    Returns:
        One label per missing relation, such as ``blocked-by #5`` or ``parent #9``.
    """
    found = read_relationships(runner, ["--issue", str(number), *_scope(args)])
    blockers = {relation.number for relation in found.blocked_by}
    missing = [f"blocked-by #{n}" for n in args.blocked_by if n not in blockers]
    wrong_parent = args.parent and found.parent != args.parent
    return missing + ([f"parent #{args.parent}"] if wrong_parent else [])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="File a friction issue through the schema v1 gate."
    )
    parser.add_argument("--title", required=True)
    parser.add_argument("--body-file", required=True)
    parser.add_argument("--label", action="append", default=[], help="Extra label, repeatable")
    parser.add_argument(
        "--blocked-by",
        action="append",
        type=_issue_number,
        default=[],
        help="Issue number, repeatable",
    )
    parser.add_argument("--parent", type=_issue_number, default=None, help="Parent issue number")
    parser.add_argument(
        "--milestone",
        required=True,
        type=_milestone_title,
        help="Milestone title; new_issue.py checks it exists before it creates the issue",
    )
    parser.add_argument("--source", choices=("agent", "human"), default="agent")
    parser.add_argument("--owner", default="")
    parser.add_argument("--repo", default="")
    parser.add_argument(
        "--dry-run", action="store_true", help="Validate and print the plan; create nothing"
    )
    return parser


def _file(runner: Runner, args: argparse.Namespace, body: str, labels: list[str]) -> int:
    number = create_issue(runner, _create_args(args, body))
    try:
        set_labels(runner, number, labels, _scope(args))
        _link(runner, args, number)
        missing = missing_relations(runner, args, number)
    except GithubScriptError as exc:
        # The issue exists. Exit 1, not the script's code, so a caller never files it again.
        print(json.dumps({"created": number, "error": str(exc)}))
        return EXIT_INVALID
    if missing:
        error = "relationship missing after read-back"
        print(json.dumps({"created": number, "error": error, "missing": missing}))
        return EXIT_INVALID
    parent = args.parent or None
    print(
        json.dumps(
            {"created": number, "labels": labels, "blocked_by": args.blocked_by, "parent": parent}
        )
    )
    return EXIT_OK


def _file_or_report(runner: Runner, args: argparse.Namespace, body: str, labels: list[str]) -> int:
    try:
        return _file(runner, args, body, labels)
    except GithubScriptError as exc:
        if exc.created is not None:
            # new_issue.py failed after the issue exists (its milestone or label step), or a
            # timed-out create may have made it. Same contract as a later step: exit 1 and the number.
            report: dict[str, object] = {"created": exc.created, "error": str(exc)}
            if exc.uncertain:
                report["uncertain"] = True
            print(json.dumps(report))
            return EXIT_INVALID
        print(str(exc), file=sys.stderr)
        return int(exc.code)


def _lib_dir() -> Path:
    # ADR-047: the host's plugin root variable first, then the plugin root this script ships
    # in. The Copilot CLI sets only COPILOT_PLUGIN_ROOT, so read it before CLAUDE_PLUGIN_ROOT.
    plugin_root = os.environ.get("COPILOT_PLUGIN_ROOT") or os.environ.get("CLAUDE_PLUGIN_ROOT")
    return Path(plugin_root) / "lib" if plugin_root else PLUGIN_ROOT / "lib"


def _body_file_rules(lib_dir: Path) -> tuple[Callable[[str], bool], Callable[..., str]]:
    """Load the github skill's body-file containment helpers from ``lib_dir``.

    The import is scoped: ``sys.path`` is left as this function found it.

    Returns:
        ``is_allowed_body_file_path`` and ``read_body_file_text`` from the shared validation module.
    """
    saved = list(sys.path)
    sys.path.insert(0, str(lib_dir))
    try:
        validation = importlib.import_module("github_core.validation")
    finally:
        sys.path[:] = saved
    return validation.is_allowed_body_file_path, validation.read_body_file_text


def _read_body(path: str) -> str | None:
    """Read the body file under the rule ``new_issue.py`` applies to ``--body-file``.

    The text goes to GitHub inline, so the path must pass the same containment check first:
    a path outside the approved roots, or a symlink that leaves them, is refused before
    any read. The rule is shared with ``new_issue.py``, not copied.

    Returns:
        The body text, or None after printing why the file cannot be used.
    """
    lib_dir = _lib_dir()
    if not lib_dir.is_dir():
        print(
            f"lib directory not found: {lib_dir}. Set COPILOT_PLUGIN_ROOT or CLAUDE_PLUGIN_ROOT "
            "to the plugin root, "
            "or run from an ai-agents checkout.",
            file=sys.stderr,
        )
        return None
    is_allowed, read_text = _body_file_rules(lib_dir)
    if not is_allowed(path):
        roots = "the repo root, a temp directory, or the git dir"
        print(f"body file must be under {roots}: {path}", file=sys.stderr)
        return None
    if not Path(path).exists():
        print(f"cannot read body: body file not found: {path}", file=sys.stderr)
        return None
    try:
        return read_text(path, allow_git_dir=True)
    except (OSError, ValueError) as exc:
        print(f"cannot read body: {exc}", file=sys.stderr)
        return None


def main(argv: list[str] | None = None, runner: Runner = default_runner) -> int:
    args: argparse.Namespace | int = parse_args(build_parser(), argv)
    if isinstance(args, int):
        return args
    body = _read_body(args.body_file)
    if body is None:
        return EXIT_CONFIG
    result = validate(body)
    if not result.valid:
        print(json.dumps({"created": None, "valid": False, "errors": result.errors}))
        return EXIT_INVALID
    labels = list(dict.fromkeys(label for label in [*args.label, *result.labels] if label))
    if args.dry_run:
        print(json.dumps({"created": None, "valid": True, "dry_run": True, "labels": labels}))
        return EXIT_OK
    return _file_or_report(runner, args, body, labels)


if __name__ == "__main__":
    sys.exit(main())
