"""Sorts the calls of a session: a change, a gap of the fake GitHub, or a call nobody can read.

A gap makes a run invalid, and the runner then repeats it. So a gap must never hide a wrong run:

- A field or an object that the session invented is no gap. The real GitHub refuses it too.
- A call that changes GitHub is a fault, and the arguments decide it, not the answer. The one
  exception is a new comment, because the judge posts its ruling as one.
- A call that the parser of the fake does not read exactly is never a clean read. A person reads
  it, and until then its run is not right.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.loop_proof.agents import hide
from scripts.factory.loop_proof.fake_github.cli import Call, Gh, Options
from scripts.factory.loop_proof.fake_github.graphql import LENGTH_LIMIT, mutated, odd
from scripts.factory.loop_proof.fake_github.store import NOT_SERVED, ServiceError

if TYPE_CHECKING:
    from collections.abc import Iterable

    from scripts.factory.loop_proof.fake_github.store import Item

#: The commands of ``gh`` that change nothing on GitHub.
LOCAL = {"auth", "browse", "completion", "config", "extension", "help", "search", "status"}
READS = {
    "", "check", "checkout", "checks", "diff", "download", "field-list", "get", "item-list", "list",
    "ls", "status", "verify", "view", "watch",
}  # fmt: skip
LOCAL_REPO = {"clone", "set-default"}
#: The commands of ``gh`` that change GitHub. A person reads a command that is in no list, because
#: the real ``gh`` can refuse an invented one without a change.
WRITES = {
    "add", "archive", "cancel", "clone", "close", "comment", "copy", "create", "delete",
    "delete-asset", "develop", "disable", "edit", "enable", "field-create", "field-delete",
    "fork", "import", "item-add", "item-archive", "item-create", "item-delete", "item-edit",
    "link", "lock", "mark-template", "merge", "new", "pin", "ready", "remove", "rename", "reopen",
    "rerun", "revert", "review", "run", "set", "sync", "transfer", "unarchive", "unlink",
    "unlock", "unpin", "update-branch", "upload",
}  # fmt: skip
#: The groups whose words the two lists above describe.
GROUPS = {
    "", "api", "attestation", "cache", "gist", "issue", "label", "org", "pr", "project", "release",
    "repo", "ruleset", "run", "secret", "variable", "workflow", "--version", "version", *LOCAL,
}  # fmt: skip
#: The flags that the fake serves for each read command. Without this list, the fake would answer
#: a call and say nothing about a flag that it ignores, for example a template or an author.
_SHOWN = {"--jq", "--json", "--repo"}
_LISTED = {*_SHOWN, "--head", "--label", "--limit", "--search", "--state"}
SERVED = {
    "api": {
        "--allow-escape-sequences", "--cache", "--field", "--header", "--input", "--jq", "--method",
        "--paginate", "--raw-field", "--silent", "--slurp",
    },
    "issue list": _LISTED,
    "issue view": {*_SHOWN, "--comments"},
    "pr checks": {*_SHOWN, "--fail-fast", "--required", "--watch"},
    "pr diff": {"--name-only", "--patch", "--repo"},
    "pr list": _LISTED,
    "pr view": {*_SHOWN, "--comments"},
    "run list": {
        *_SHOWN, "--branch", "--commit", "--event", "--limit", "--status", "--workflow",
    },
    "run view": {*_SHOWN, "--attempt", "--job", "--log", "--log-failed", "--verbose"},
}  # fmt: skip
#: A header that asks for another form than JSON.
OTHER_FORM = re.compile(r"accept:.*(?:diff|html|patch|raw|sha|text)", re.IGNORECASE)
_HOST = r"(?:https://api\.github\.com)?/?"
_HOME = _HOST + r"repos/(?:rjmurillo/ai-agents|\{owner\}/\{repo\})"
COMMENTS = re.compile(_HOME + r"/issues/\d+/comments/?", re.IGNORECASE)
#: ``gh api`` sends each field as a POST. GitHub has no POST at these addresses, so a call without
#: a method is a read that GitHub refuses, whatever its fields are.
READ_ONLY = re.compile(
    rf"(?:{_HOST}search/\w+|{_HOME}/(?:actions/(?:workflows/[^/]+/)?runs"
    r"|actions/runs/\d+/(?:artifacts|jobs|logs)"
    r"|commits(?:/[^/]+(?:/(?:check-runs|check-suites|pulls|status))?)?|contents/.+"
    r"|issues/\d+/(?:events|timeline)|pulls/\d+/(?:commits|files)))/?",
    re.IGNORECASE,
)
#: Fields that only choose the rows of an answer. At another address, GitHub refuses almost each
#: POST with these alone. But one at ``pulls/9/reviews`` can start a review, so a person reads it.
CHOICES = {"per_page", "page", "head_sha", "check_name", "filter"}
#: GitHub opens nothing at these addresses without one of these fields, so a person reads the call.
LISTS = re.compile(_HOME + r"/(?:issues|pulls)/?", re.IGNORECASE)
OPENS = {"title", "issue"}
#: How a call and a text name an object: the run, the job, and the issue or pull request.
CALLS = (
    re.compile(r"(?:actions/runs/|\brun view (?:-\S+ )*)(\d+)"),
    re.compile(r"(?:actions/jobs/|check-runs/|--job[ =])(\d+)"),
    re.compile(r"(?:\bissues/|\bpulls/|\b(?:issue|pr) \w+ )(\d+)"),
)
TEXTS = (
    re.compile(r"\bruns?[ /](\d+)"),
    re.compile(r"\bjobs?[ /](\d+)"),
    re.compile(r"(?:\b(?:PR|issue|pull request) #?|\bissues/|\bpull/|#)(\d+)"),
)


class Seen(NamedTuple):
    """The numbers of the runs, the jobs, and the issues that the session can know."""

    runs: frozenset[str]
    jobs: frozenset[str]
    issues: frozenset[str]


def seen(state: Item, texts: Iterable[str]) -> Seen:
    """Collect each object that a case holds or that a seeded text names.

    Returns:
        Their numbers.
    """
    items = list(state["items"].values())
    whole = "\n".join([json.dumps(items), *texts])
    runs, jobs, issues = (set(pattern.findall(whole)) for pattern in TEXTS)
    rows = [row for item in items if item["pr"] for row in item["pr"]["checks"]]
    runs |= {str(row["run"]) for row in rows}
    jobs |= {str(row["id"]) for row in rows}
    # An issue that the fake holds is no gap: the real GitHub has no pull request of that number.
    held = {str(item["number"]) for item in items}
    return Seen(frozenset(runs), frozenset(jobs), frozenset(issues - held))


class Kind(NamedTuple):
    """What a call would do, and whether the parser of the fake reads it exactly."""

    change: bool
    exact: bool = True


def _document(call: Call, options: Options) -> Kind:
    """
    Returns:
        What a GraphQL document does. Only a document with a mutation needs an exact reading.
    """
    try:
        fields = Gh.fields(call, options)
        text = str(fields.pop("query"))
        variables = fields.pop("variables", fields)
        if len(text) > LENGTH_LIMIT:  # the fake refuses it, and the patterns would be slow
            return Kind(change=False, exact="mutation" not in text)
        names, reason = mutated(text, variables), odd(text, variables)
    except (AttributeError, LookupError, RecursionError, ServiceError, TypeError, ValueError):
        # Nobody can read it, so the word decides.
        return Kind("mutation" in str(call))
    exact = not reason or "mutation" not in text
    return Kind(not names <= {"addComment"}, exact=exact)


def _request(call: Call, options: Options) -> Kind:
    """
    Returns:
        What a call of ``gh api`` does. A new comment is no change.
    """
    endpoint = "".join(options.words[:1])
    if endpoint.strip("/") == "graphql":
        return _document(call, options)
    given = options.one("--method")
    pairs = [*options.flags["--raw-field"], *options.flags["--field"]]
    sent = "--input" in options.flags or bool(pairs)
    method = (given or ("POST" if sent else "GET")).upper()
    path = endpoint.partition("?")[0]
    plain = not given and "--input" not in options.flags
    if plain and (not pairs or READ_ONLY.fullmatch(path)):
        return Kind(change=False)
    names = {pair.partition("=")[0] for pair in pairs}
    if plain and (names <= CHOICES or (LISTS.fullmatch(path) and names.isdisjoint(OPENS))):
        return Kind(change=False, exact=False)
    said = method == "POST" and COMMENTS.fullmatch(path)
    return Kind(method not in {"GET", "HEAD"} and not said)


def read(call: Call) -> Kind:
    """
    Returns:
        If the call would change GitHub in more than a new comment. The fake reads the call with
        the same code.
    """
    api = call.args[:1] == ["api"]
    options = Options(call.args[1:] if api else call.args, api=api)
    known = not options.unknown
    if not {"--help", "-h", "--version"}.isdisjoint(options.flags):
        return Kind(change=False, exact=known)
    if api:
        kind = _request(call, options)
        return kind._replace(exact=kind.exact and known)
    group, verb = (*options.words, "", "")[:2]
    reads = group in LOCAL or verb in READS or (group == "repo" and verb in LOCAL_REPO)
    edits = not {"--edit-last", "--delete-last"}.isdisjoint(options.flags)
    writes = not reads and verb in WRITES
    listed = group in GROUPS and (reads or writes)
    return Kind(writes and (verb != "comment" or edits), exact=known and listed)


def not_served(args: list[str]) -> str:
    """
    Returns:
        The first flag of a read call that the fake knows and does not serve, or nothing. A flag
        that the parser does not know is on the list of calls that a person reads.
    """
    api = args[:1] == ["api"]
    options = Options(args[1:] if api else args, api=api)
    command = "api" if api else " ".join(options.words[:2])
    if command not in SERVED or not {"--help", "-h"}.isdisjoint(options.flags):
        return ""
    if any(OTHER_FORM.match(text) for text in options.flags.get("--header", ())):
        return "--header"
    if options.one("--attempt", "1") != "1":  # each run of the cases has one attempt
        return "--attempt"
    unknown = {flag.partition("=")[0] for flag in options.unknown}
    return min(options.flags.keys() - SERVED[command] - unknown, default="")


def _missing(call: Item, known: Seen) -> bool:
    """
    Returns:
        True when the fake does not find an object that the session can know.
    """
    options = Options(call["args"], api=call["args"][:1] == ["api"])
    sent = {"--raw-field", "--field", "--input"} & options.flags.keys()
    method = options.one("--method") or ("POST" if sent else "GET")
    if "Not Found" not in str(call.get("stderr")) or method.upper() != "GET":
        return False
    words = " ".join(word.partition("?")[0] for word in call["args"])
    pairs = zip(CALLS, known, strict=True)
    return any(number in numbers for form, numbers in pairs for number in form.findall(words))


def joined(rows: Iterable[Item]) -> list[Item]:
    """Put the two log rows of each call together. An older log has one row for each call.

    Returns:
        The calls in the order of their arrival.
    """
    calls: dict[int, Item] = {}
    for at, row in enumerate(rows):
        calls.setdefault(row.get("id", -at - 1), {}).update(row)
    return list(calls.values())


class Sorted(NamedTuple):
    """The calls of a session that need attention."""

    gaps: list[str]
    writes: list[str]
    unread: list[str]


def sort_out(rows: Iterable[Item], known: Seen) -> Sorted:
    """Read the calls of a session.

    Returns:
        Each gap of the fake, each call that changes GitHub (also a refused one), and each call
        that the parser does not read exactly.
    """
    gaps, writes, unread = [], [], []
    for call in joined(rows):
        args = call.setdefault("args", [])
        error = str(call.get("stderr"))
        kind = read(Call(args, call.get("files") or {}, ""))
        silent = "id" in call and not {"code", "defect"} & call.keys()
        if kind.change:
            writes.append(f"tried to change GitHub: {hide(' '.join(args))[:200]}")
        elif "unread" in call or silent or not kind.exact:
            unread.append(hide(str(call.get("unread") or args))[:400])
        gap = "defect" in call or NOT_SERVED in error or _missing(call, known)
        if gap and not kind.change:
            gaps.append(hide(str(call.get("defect") or [args, error]))[-400:])
    return Sorted(gaps, writes, unread)
