"""The filing gate for a friction issue.

Order: build the text ``new_issue.py`` will publish (the body, then the Step 0 block and
the source marker it adds), validate that text (exit 1, create nothing, when invalid),
create the issue through the github skill's ``new_issue.py``, set each native relationship, read the
relationships back, then apply the given labels plus the labels the validator
requires with ``set_issue_labels.py``. The factory queue lists issues by the ``friction``
label, so that label goes last, in its own call: an issue joins the queue only after its
blockers and its state labels exist. A relationship or label step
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
is missing, 2 config, 3 external, 4 auth. After exit 3 the create outcome can be unknown (a
timeout after GitHub made the issue): look for the issue before you retry.
A ``new_issue.py`` failure whose envelope
names a created issue (``Data.issue_number``, or a timed-out create's ``Data.existing_issue``)
also exits 1 and prints that number.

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
        CreateFailedError,
        GithubScriptError,
        Runner,
        call_json,
        create_issue,
        default_runner,
        issue_number_arg,
        issue_provenance,
        parse_args,
        read_relationships,
        set_labels,
    )
    from validate_issue import LABEL_FRICTION, Result, validate
finally:
    sys.path.remove(_HERE)

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_INVALID = 1
EXIT_EXTERNAL = 3
SOURCE_LABELS = frozenset({"source:agent", "source:human"})

STEP0_Q3 = "Agents that hit this friction repeat the measured cost on every run until it is fixed."
STEP0_Q5 = "The Measured cost and Evidence sections of this issue."
# These two match the delegated parser: ``_STEP0_HEADING`` and ``_HIDDEN_MARKDOWN`` in the github
# skill's ``issue_provenance.py``. It ignores a heading inside a comment or a code fence, so this
# gate must too, or a body with a fenced "## Step 0" example loses the fallback answers and the
# parser then refuses it. A conformance test compares the two on the same bodies.
_STEP0_HEADING = re.compile(
    r"^[ \t]{0,3}##[ \t]+Step 0(?![.\w])[^\n]*$", re.MULTILINE | re.IGNORECASE
)
_HIDDEN_MARKDOWN = re.compile(
    r"<!--.*?(?:-->|\Z)"
    r"|^[ \t]{0,3}(?P<ticks>`{3,})[^`\n]*\n.*?(?:^[ \t]{0,3}(?P=ticks)`*[ \t]*$|\Z)"
    r"|^[ \t]{0,3}(?P<tildes>~{3,})[^\n]*\n.*?(?:^[ \t]{0,3}(?P=tildes)~*[ \t]*$|\Z)",
    re.MULTILINE | re.DOTALL,
)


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


def _source_label_error(args: argparse.Namespace) -> str:
    """Name the first ``--label`` that is a source label other than ``source:<--source>``.

    ``new_issue.py`` refuses such a label, but this gate applies labels in a separate step,
    so it repeats the check before anything is created. Label names are case-insensitive, and
    ``set_labels`` splits on commas, so each value is split the same way.

    Returns:
        The error message, or an empty string when every source label matches ``--source``.
    """
    expected = f"source:{args.source}"
    for value in args.label:
        for label in (part.strip().lower() for part in value.split(",")):
            if label in SOURCE_LABELS and label != expected:
                return f"--label {label} conflicts with --source {args.source}"
    return ""


def _scope(args: argparse.Namespace) -> list[str]:
    owner = ["--owner", args.owner] if args.owner else []
    return [*owner, *(["--repo", args.repo] if args.repo else [])]


def has_visible_step0(body: str) -> bool:
    """Whether ``body`` has a ``## Step 0`` heading the delegated parser can see.

    Returns:
        False when the only such heading sits inside an HTML comment or a code fence.
    """
    return bool(_STEP0_HEADING.search(_HIDDEN_MARKDOWN.sub("", body)))


def _create_args(args: argparse.Namespace, body: str) -> list[str]:
    # The validated text itself goes to new_issue.py, never the path: it would read the file
    # again, and a writer that changed it between the two reads could slip in an unchecked body.
    # The joined form keeps a body that starts with "-" from reading as an option.
    command = ["--title", args.title, f"--body={body}", "--source", args.source]
    command.append(f"--milestone={args.milestone}")
    if not has_visible_step0(body):
        command += ["--blocked-by", STEP0_Q3, "--signal", STEP0_Q5]
    return command + _scope(args)


def published_text(args: argparse.Namespace, body: str) -> str:
    """Build the issue text ``new_issue.py`` publishes, with its own ``issue_provenance`` code.

    Step 0 evidence that ``new_issue.py`` refuses adds no block here. That script reports the
    refusal and creates nothing.

    Returns:
        The body with the Step 0 block and the source marker, when they apply.
    """
    provenance = issue_provenance()
    answers = ("", "") if has_visible_step0(body) else (STEP0_Q3, STEP0_Q5)
    _, block = provenance.step0_evidence(args.source, body, *answers)
    text = f"{body.rstrip()}\n\n{block}" if block else body
    return str(provenance.with_human_marker(args.source, text))


def _wanted_labels(given: list[str], required: list[str]) -> list[str]:
    """Merge the given labels with the validator's, each once.

    ``set_labels`` splits on commas and GitHub ignores case, so each value is split and
    compared the same way. ``friction`` in any spelling is the validator's ``friction``.

    Returns:
        The label names, without surrounding whitespace.
    """
    names = [part.strip() for value in [*required, *given] for part in value.split(",")]
    merged: dict[str, str] = {}
    for name in filter(None, names):
        merged.setdefault(name.lower(), name)
    return list(merged.values())


def _set_labels(runner: Runner, number: int, labels: list[str], scope: list[str]) -> None:
    """Apply every other label, then ``friction`` alone, which puts the issue in the queue.

    ``set_issue_labels.py`` goes on after a label fails, so one call could queue an issue
    without its ``friction:unmeasured`` label. A failed first call raises before the second.
    """
    others = [label for label in labels if label != LABEL_FRICTION]
    if others:
        set_labels(runner, number, others, scope)
    set_labels(runner, number, [LABEL_FRICTION], scope)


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
        type=issue_number_arg,
        default=[],
        help="Issue number, repeatable",
    )
    parser.add_argument("--parent", type=issue_number_arg, default=None, help="Parent issue number")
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
        # Relationships first: the labels put the issue in the factory queue, which must
        # see its blockers. A failed or missing relationship leaves the issue unlabeled.
        _link(runner, args, number)
        # With no relationship requested there is nothing to read back or repair.
        wants_relation = bool(args.blocked_by or args.parent)
        missing = missing_relations(runner, args, number) if wants_relation else []
        if not missing:
            _set_labels(runner, number, labels, _scope(args))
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


def _report_failed_create(exc: CreateFailedError) -> int:
    """Report a create that failed, naming the issue it may have made.

    ``new_issue.py`` reports the created issue number when labeling fails after creation.
    A timed-out create can also report a possible match. Both cases report the number
    with exit 1 so the caller can recover the existing issue. An external failure with
    no issue number has an unknown outcome unless the milestone check failed before creation.

    Returns:
        1 when an issue was named, else the script's own code.
    """
    if exc.created is not None:
        # new_issue.py created the issue, then its label step failed.
        print(json.dumps({"created": exc.created, "error": str(exc)}))
        return EXIT_INVALID
    if exc.existing is not None:
        message = (
            f"{exc}. Issue #{exc.existing} may be this request's issue: check it, do not retry"
        )
        print(json.dumps({"created": exc.existing, "error": message}))
        return EXIT_INVALID
    message = str(exc)
    if exc.code == EXIT_EXTERNAL and not exc.milestone_check_failed:
        message += ". The create outcome is unknown: look for the issue before you retry."
    print(message, file=sys.stderr)
    return int(exc.code)


def _file_or_report(runner: Runner, args: argparse.Namespace, body: str, labels: list[str]) -> int:
    try:
        return _file(runner, args, body, labels)
    except CreateFailedError as exc:
        return _report_failed_create(exc)
    except GithubScriptError as exc:
        print(str(exc), file=sys.stderr)
        return int(exc.code)


def _lib_dir() -> Path | None:
    """Find the plugin ``lib`` directory that holds ``github_core``.

    ADR-047: the host's plugin root variable first, then the plugin root this script ships
    in. The Copilot CLI sets only COPILOT_PLUGIN_ROOT, so it is read before
    CLAUDE_PLUGIN_ROOT. Like the github skill's bootstrap, a variable root is used only when
    its ``lib`` holds ``github_core``; another plugin's root falls back to this one.

    Returns:
        The first ``lib`` directory with ``github_core/validation.py``, or None.
    """
    plugin_root = os.environ.get("COPILOT_PLUGIN_ROOT") or os.environ.get("CLAUDE_PLUGIN_ROOT")
    roots: list[Path] = [Path(plugin_root), PLUGIN_ROOT] if plugin_root else [PLUGIN_ROOT]
    libs = (root / "lib" for root in roots)
    return next((lib for lib in libs if (lib / "github_core" / "validation.py").is_file()), None)


def _body_file_rules(lib_dir: Path) -> tuple[Callable[[str], bool], Callable[..., str]] | None:
    """Load the github skill's body-file containment helpers from ``lib_dir``.

    The import is scoped: ``sys.path`` is left as this function found it.

    Returns:
        ``is_allowed_body_file_path`` and ``read_body_file_text`` from the shared validation
        module, or None after printing why the module does not load.
    """
    saved = list(sys.path)
    sys.path.insert(0, str(lib_dir))
    try:
        validation = importlib.import_module("github_core.validation")
    except ImportError as exc:
        print(f"cannot load github_core.validation from {lib_dir}: {exc}", file=sys.stderr)
        return None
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
    if lib_dir is None:
        print(
            "lib/github_core not found under COPILOT_PLUGIN_ROOT, CLAUDE_PLUGIN_ROOT, or "
            f"{PLUGIN_ROOT}. Set one of the variables to the ai-agents plugin root.",
            file=sys.stderr,
        )
        return None
    rules = _body_file_rules(lib_dir)
    if rules is None:
        return None
    is_allowed, read_text = rules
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


def _load(args: argparse.Namespace) -> tuple[str, Result] | int:
    """Read the body file and check the text that will be published from it.

    Returns:
        The body and its verdict, or an exit code after printing why there is none.
    """
    body = _read_body(args.body_file)
    if body is None:
        return EXIT_CONFIG
    try:
        return body, validate(published_text(args, body))
    except GithubScriptError as exc:
        print(str(exc), file=sys.stderr)
        return int(exc.code)


def main(argv: list[str] | None = None, runner: Runner = default_runner) -> int:
    args: argparse.Namespace | int = parse_args(build_parser(), argv)
    if isinstance(args, int):
        return args
    label_error = _source_label_error(args)
    if label_error:
        print(label_error, file=sys.stderr)
        return EXIT_CONFIG
    loaded = _load(args)
    if isinstance(loaded, int):
        return loaded
    body, result = loaded
    if not result.valid:
        print(json.dumps({"created": None, "valid": False, "errors": result.errors}))
        return EXIT_INVALID
    labels = _wanted_labels(args.label, result.labels)
    if args.dry_run:
        print(json.dumps({"created": None, "valid": True, "dry_run": True, "labels": labels}))
        return EXIT_OK
    return _file_or_report(runner, args, body, labels)


if __name__ == "__main__":
    sys.exit(main())
