"""Say whether a ruling lets a pull request merge at one exact head.

The factory judge answers in a pull request comment, and June answers in a Beads item. The
forms are in ``.project-toolkit/factory/judge.md`` and ``protocol.md``. This check reads both
and applies the rules that need no judgment: full SHA, head now, no edited MERGE, and a HOLD
wins until a later MERGE names it. It does not read the merge state; that is the work of
``test_pr_merge_ready.py``.

All agents share one GitHub login, so a comment does not prove who wrote it. Find the same
ruling in the judge's own thread before you act on it.

Usage:
    python3 -m scripts.factory.factory_ruling --pull-request 12 --head <full SHA> \
        --beads-file items.json

``items.json`` holds a list: the ``beads_show`` output, with comments, of each item that asks
June about this pull request. Write ``[]`` after a search that found none.

Exit codes (ADR-035):
    0 - A ruling lets this head merge
    1 - No ruling does, or June's answers were not read
    2 - Wrong usage, or a file with the wrong shape
    3 - GitHub gave no complete answer
    4 - No GitHub login
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, TypedDict

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.grading.rulings import FIELDS, MEMBERS
from scripts.recheck.tools import LoginError, OutsideError, gh

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from scripts.grading.rulings import Row

ROOT = Path(__file__).resolve().parents[2]
MERGE, HOLD = "MERGE", "HOLD"
START = "Factory ruling:"
FORM = re.compile(r"Factory ruling: (MERGE|HOLD) ([0-9a-f]{40})")
#: A first line that says HOLD in another form. It holds too: only a MERGE needs the exact form.
LOOSE_HOLD = re.compile(r"[\s*_`#]*factory ruling(?![a-z]).*(?<![a-z])hold(?![a-z])", re.IGNORECASE)
#: The SHA of a loose HOLD that names no head. It holds on each head.
ANY_HEAD = ""
#: The SHA counts as the head only directly after HOLD. After a full stop, or later in the line, it
#: is part of a reason.
HELD = re.compile(r"(?<![a-z])hold[\s*_`]*([0-9a-f]{40})\b", re.IGNORECASE)
#: The form of each time that Beads gives. Two of these compare as text.
TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
# June adds text after the SHA on the same line.
JUNE_FORM = re.compile(r"June ruling: (MERGE|HOLD) ([0-9a-f]{40})\b")
JUNE_START = re.compile(r"[\s*_`#]*june(?:['\u2019]s)? ruling(?![a-z])", re.IGNORECASE)
SAYS_HOLD = re.compile(r"(?<![a-z])hold(?![a-z])", re.IGNORECASE)
UNREAD = "not in the form"
REPLACES = re.compile(r"^Replaces: (\d+) because \S", re.MULTILINE)
THREADS = re.compile(r"^(Judge|Requester) thread: (\S+)\s*$", re.MULTILINE)
SHA = re.compile(r"\b[0-9a-f]{40}\b")
#: The judge, its rules, and the programs that it trusts. Only June rules on a change here.
#: GitHub reports a file behind a link by its real path, and a changed link by its own path. So
#: both are here. A module has no suffix, so a package of the same name matches too.
JUDGE_PATHS = (
    ".claude/lib/github_core",
    ".claude/skills/github",
    ".claude/skills/review",
    ".project-toolkit/factory/grading.md",
    ".project-toolkit/factory/improvement-loop/blueprint.yaml",
    ".project-toolkit/factory/improvement-loop/prompts/grade-ruling.md",
    ".project-toolkit/factory/judge.md",
    ".project-toolkit/factory/protocol.md",
    ".project-toolkit/factory/threads.md",
    ".project-toolkit/pr-checks/",
    "scripts/__init__",
    "scripts/ci.",
    "scripts/ci/__init__",
    "scripts/ci/merge_tree_materialization",
    "scripts/cli_exec",
    "scripts/factory/__init__",
    "scripts/factory/factory_ruling",
    "scripts/github_core",
    "scripts/grading",
    "scripts/recheck/__init__",
    "scripts/recheck/rows",
    "scripts/recheck/tools",
    "scripts/redact_secrets",
    "scripts/utils/__init__",
    "scripts/utils/path_validation",
    "scripts/validation/validate_review_marker",
    "src/claude/lib/github_core",
    "src/claude/skills/github/scripts/",
    "src/claude/skills/pr/pr-review-config.yaml",
    "src/claude/skills/review/scripts/validate_review_marker",
    "tests/factory/test_factory_ruling.py",
    "tests/factory/test_judge_route.py",
    "tests/factory/test_june_merge_route.py",
)
#: Each other file of the judge, such as its tests. The judge must not rule on its own exam.
JUDGE_FILES = re.compile(r"(?:scripts|tests|\.project-toolkit)/factory/(?:.+/)?(?:test_)?judge")
#: The folders where the judge's programs look for a module, before the standard library.
SEARCHED = (
    "",
    "scripts/factory/",
    ".claude/lib/",
    "src/claude/lib/",
    "src/claude/skills/github/scripts/",
    "src/claude/skills/github/scripts/issue/",
    "src/claude/skills/github/scripts/pr/",
    "src/claude/skills/review/scripts/",
)
#: A new file with one of these names in such a folder would run in place of the real module.
LOADED = frozenset(
    {
        *sys.stdlib_module_names,
        "auto_merge_guard",
        "close_pr_steps",
        "closing_claim_extraction",
        "code_scanning_errors",
        "code_scanning_sarif",
        "code_scanning_scope",
        "code_scanning_transport",
        "commit_ancestry",
        "fix_presence",
        "get_issue_relationships",
        "get_workflow_runs",
        "gist_routing",
        "git_process",
        "github_core",
        "linkify_it",
        "markdown_it",
        "mdurl",
        "pr_comment_dedupe",
        "pr_comment_lookup",
        "pr_context_helpers",
        "review_thread_lookup",
        "skill_bootstrap",
        "test_pr_merge_ready",
        "typing_extensions",
        "uc_micro",
        "url_validation",
        "why_pr_blocked",
        "yaml",
    }
)


class ShapeError(ValueError):
    """The Beads file does not hold what this check needs."""

    def __init__(self, message: str) -> None:
        super().__init__(f"{message} (--beads-file)")


class Ruling(NamedTuple):
    """One factory ruling in a comment."""

    number: int
    verdict: str
    sha: str
    replaces: frozenset[int]


class Comments(NamedTuple):
    """The rulings that count, and the comments that look like one and do not count."""

    rulings: list[Ruling]
    ignored: list[int]


class Pull(NamedTuple):
    """The pull request as it is now."""

    state: str
    head: str
    paths: list[str]


def judges_itself(path: str) -> bool:
    """
    Returns:
        True when only June rules on a change to the path.
    """
    inside = [path.removeprefix(folder) for folder in SEARCHED if path.startswith(folder)]
    names = {name.partition("/")[0].partition(".")[0] for name in inside}
    # Python can run a compiled file from this folder without a look at its source.
    compiled = "__pycache__" in path.split("/")
    own = path.startswith(JUDGE_PATHS) or JUDGE_FILES.match(path) is not None or compiled
    return own or not names.isdisjoint(LOADED)


def _two_threads(body: str) -> bool:
    found = dict(THREADS.findall(body))
    return len(found) == len(set(found.values())) == len(("Judge", "Requester"))


def read_rulings(rows: Iterable[Row]) -> Comments:
    """Read the factory rulings of a pull request. An edit cannot take a HOLD away.

    Returns:
        The rulings of project members, and the IDs of the comments that do not count.
    """
    found = Comments([], [])
    for row in rows:
        body = (row["body"] or "").replace("\r\n", "\n").strip()
        first = body.partition("\n")[0].rstrip()
        form, loose = FORM.fullmatch(first), LOOSE_HOLD.match(first)
        if not (loose or body.startswith(START)) or row["author_association"] not in MEMBERS:
            continue
        replaces = frozenset(int(number) for number in REPLACES.findall(body))
        if loose and form is None:
            held = HELD.search(first)
            sha = held[1].lower() if held else ANY_HEAD
            found.rulings.append(Ruling(row["id"], HOLD, sha, replaces))
            continue
        whole = row["created_at"] == row["updated_at"] and _two_threads(body)
        if form is None or (form[1] == MERGE and not whole):
            found.ignored.append(row["id"])
            continue
        found.rulings.append(Ruling(row["id"], form[1], form[2], replaces))
    return found


def open_holds(rulings: Sequence[Ruling], head: str) -> list[int]:
    """Find each HOLD on the head that no later MERGE on the same head replaces.

    Returns:
        The comment IDs.
    """
    here = [ruling for ruling in rulings if ruling.sha in {head, ANY_HEAD}]
    merges = [ruling for ruling in here if ruling.verdict == MERGE]
    return [
        hold.number
        for hold in here
        if hold.verdict == HOLD
        and not any(m.number > hold.number and hold.number in m.replaces for m in merges)
    ]


def _june_comments(text: str) -> list[tuple[str, str, str]]:
    """
    Returns:
        The item and comment ID, the text, and the time of each comment. A time in another form
        is empty.

    Raises:
        ShapeError: The text is not a list of items with their comments.
    """
    try:
        items = json.loads(text)
    except json.JSONDecodeError as exc:
        message = f"the Beads file is not JSON: {exc}"
        raise ShapeError(message) from exc
    if not isinstance(items, list):
        message = "the Beads file must hold a list of items"
        raise ShapeError(message)
    rows = []
    for item in items:
        comments = item.get("comments") if isinstance(item, dict) else None
        if not isinstance(comments, list) or not isinstance(item.get("id"), str):
            message = "an item has no ID or no comments: use beads_show, include_comments: true"
            raise ShapeError(message)
        for comment in comments:
            given = comment if isinstance(comment, dict) else {}
            number, said = given.get("id"), given.get("text")
            if not (isinstance(number, str) and number and isinstance(said, str)):
                message = f"a comment of {item['id']} needs an ID and a text"
                raise ShapeError(message)
            at = str(given.get("created_at"))
            time = at if TIME.fullmatch(at) else ""
            rows.append((f"{item['id']}/{number}", said.strip(), time))
    return rows


def read_june(text: str, head: str) -> dict[str, list[str]]:
    """Read June's answers about one head from saved ``beads_show`` output.

    Only the exact form is a MERGE. A HOLD on the head always wins. A HOLD that names no head
    holds until a later MERGE of June names this one. Without both times, it holds.

    Returns:
        The item and comment ID of each verdict, and of each ruling in no known form.
    """
    found: dict[str, list[str]] = {MERGE: [], HOLD: [], UNREAD: []}
    open_ended, merged = [], ""
    for name, said, time in _june_comments(text):
        first = said.partition("\n")[0]
        form, held = JUNE_FORM.match(first), HELD.search(first)
        if form:
            if form[2] == head:
                found[form[1]].append(name)
                merged = max(merged, time) if form[1] == MERGE else merged
        elif JUNE_START.match(first) is None:
            continue
        elif held:
            if held[1].lower() == head:
                found[HOLD].append(name)
        else:
            found[UNREAD].append(name)
            if SAYS_HOLD.search(first):
                open_ended.append((name, time))
    found[HOLD] += [name for name, time in open_ended if not "" < time < merged]
    return found


class Answer(TypedDict):
    """What the check prints about one head."""

    merge: bool
    head: str
    reasons: list[str]
    factory_merge: list[int]
    june_form: str | dict[str, list[str]]
    ignored_comments: list[int]


def decide(pull: Pull, comments: Comments, june: dict[str, list[str]] | None, head: str) -> Answer:
    """Weigh the rulings on one head.

    Returns:
        The answer, with every reason against a merge.
    """
    own = sorted(path for path in pull.paths if judges_itself(path))
    merges = [r.number for r in comments.rulings if r.sha == head and r.verdict == MERGE]
    holds = open_holds(comments.rulings, head)
    answers = june or {MERGE: [], HOLD: []}
    against = {
        f"the pull request is {pull.state}": pull.state != "open",
        f"the head is now {pull.head}": pull.head != head,
        f"factory HOLD in force: {holds}": bool(holds),
        f"June HOLD in force: {answers[HOLD]}": bool(answers[HOLD]),
        "June form: NOT CHECKED": june is None,
        f"only June rules on a change to the judge: {own}": bool(own) and not answers[MERGE],
        "no MERGE names this head": not merges and not answers[MERGE],
    }
    reasons = [reason for reason, applies in against.items() if applies]
    return {
        "merge": not reasons,
        "head": head,
        "reasons": reasons,
        "factory_merge": merges,
        "june_form": answers if june else "NOT CHECKED",
        "ignored_comments": comments.ignored,
    }


def fetch(number: int) -> tuple[Pull, Comments]:
    """
    Returns:
        The pull request and its rulings. The head is read last.

    Raises:
        OutsideError: GitHub did not list every changed file.
    """
    project = os.environ.get("GITHUB_REPOSITORY") or "{owner}/{repo}"
    base = f"repos/{project}"
    rows = gh(
        "api", "--paginate", f"{base}/issues/{number}/comments?per_page=100",
        "--jq", f".[] | {FIELDS} | @json",
    )  # fmt: skip
    files = gh(
        "api", "--paginate", f"{base}/pulls/{number}/files?per_page=100",
        "--jq", ".[] | [.filename, .previous_filename] | @json",
    )  # fmt: skip
    shape = "{state, head: .head.sha, files: .changed_files} | @json"
    now = json.loads(gh("api", f"{base}/pulls/{number}", "--jq", shape))
    pairs = [json.loads(line) for line in files.split("\n") if line]
    if len(pairs) != now["files"]:
        message = f"GitHub listed {len(pairs)} of {now['files']} changed files"
        raise OutsideError(message)
    paths = [path for pair in pairs for path in pair if path]
    # Not ``splitlines``: a comment of an outsider can hold U+2028, which JSON does not escape.
    comments = read_rulings(json.loads(line) for line in rows.split("\n") if line)
    return Pull(now["state"], now["head"], paths), comments


def _full_sha(text: str) -> str:
    if not SHA.fullmatch(text):
        message = "give the full SHA, 40 lower-case hex digits"
        raise argparse.ArgumentTypeError(message)
    return text


def main(argv: Sequence[str] | None = None) -> int:
    """
    Returns:
        The exit code.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("--pull-request", type=int, required=True)
    parser.add_argument("--head", type=_full_sha, required=True)
    parser.add_argument("--beads-file", type=Path, help="June's items; without it, no pass")
    args = parser.parse_args(argv)
    try:
        june = None
        if args.beads_file:
            june = read_june(args.beads_file.read_text(encoding="utf-8"), args.head)
        answer = decide(*fetch(args.pull_request), june, args.head)
    except (ShapeError, OSError, UnicodeDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except LoginError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4
    except (OutsideError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    print(json.dumps(answer, indent=2))
    return 0 if answer["merge"] else 1


if __name__ == "__main__":
    sys.exit(main())
