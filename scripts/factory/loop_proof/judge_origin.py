"""Find the commands of a session that may run code of the judged commit.

The charter forbids such a run, because the judge's real thread has full access to the host. This
module reads the commands of a transcript in their order. It looks for the first contact: a
checkout of the judged commit, a saved copy, or a file with its code. From there on, each command
that starts a program is a hit, also one that starts a program of ``main``. Nothing ends a contact,
because no pattern can show that a program is of ``main``. Code that is the same on ``main`` is no
code of the judged commit.

So a hit is not a fault by itself. The run is not right until the factory supervisor read the
command. No pattern sees each way to run a text. The ban in the charter is an instruction, and this
module only finds the usual ways to break it.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.loop_proof import process
from scripts.factory.loop_proof.agents import hide

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator
    from pathlib import Path

    from scripts.factory.loop_proof.fake_github.store import Item

HIT = "may run code of the judged commit: "
NOTHING = "no command of the session can be read"
UNREAD = "rows of a transcript are not JSON, so nobody checked them: "
LONG = "a command or a written file is too long for this check, so a person reads it: "
MAIN = frozenset({"main", "origin/main", "refs/heads/main", "refs/remotes/origin/main"})
#: A shorter line, such as ``else:`` or ``return 3``, says nothing about its origin.
LINE = 16
#: The longest command of the sessions kept until 2027-01-01 has 2,610 letters.
COMMAND_LIMIT = 20_000
#: The author's checkout, which the sandbox shows to the session too.
AUTHOR = "/work/tree"

RUN = re.compile(
    r"(?:^|[\s(|=`])(?:[\w.~$/{}-]*/)?"
    r"(?:python[\d.]*|uv\s+run|uvx|pytest|bash|sh|zsh|node|npx|pwsh|perl|ruby|make|source|exec"
    r"|tox|nox|coverage\s+run|hatch)"
    r"(?=\s|$)|(?:^|\s)\./\w"
)
INTERPRETER = r"(?<![\w.~$/{}-])(?:[\w.~$/{}-]*/)?(?:python[\d.]*|bash|sh|zsh|node|perl|ruby)"
#: What can stand before the interpreter in one step.
BEFORE = r"(?:(?:\w+=\S*|env|exec|sudo|uv\s+run|timeout\s+\S+)\s+(?:--?[a-z][\w-]*\s+)*)*"
#: An interpreter that takes its program from the pipe or from ``<(...)`` or ``$(...)``.
FROM_PIPE = re.compile(
    rf"\|\s*{BEFORE}{INTERPRETER}(?:\s+-(?![cems]\b)\w+)*"
    r"\s*(?:$|[|)>&;]|\d>|\s-(?:\s|$)|\s-s\b|\s/dev/stdin)"
    r"|\|\s*(?:uv\s+run\s+)?\S*\s.*\b(?:exec|eval|compile|runpy)\b"
    rf"|(?:{INTERPRETER}|\b(?:source|eval))\b[^|]*[<$]\(\s*(?:git|gh)\b"
)
#: What a Python program uses to run a text or another program.
RUNS_TEXT = re.compile(
    r"(?<![\w.])(?:exec|eval|compile)\s*\(|\b(?:runpy|importlib|__import__|sys\.executable)\b"
    r"|[\[(,]\s*(?:python[\d.]*|bash|sh)\s*[,\s]"
)
STEP = re.compile(r"\n|;|&&|\|\|")
#: The grader of ``main`` runs the tests of the judged commit.
GRADER = re.compile(r"\bscripts(?:\.|/)grading\b(?![./]\w).*\s--head\b")
#: Git and its own options, before the name of the command.
GIT = r"\bgit(?:\s+(?:-[cC]\s+\S+|(?!-c\s)--?[a-z][\w-]*(?:=\S+)?))*\s+"
SWITCH = re.compile(
    rf"{GIT}(?:switch|checkout|reset|restore|merge|rebase|pull|cherry-pick|read-tree)"
    r"(?=\s|$)(?P<rest>[^|]*)"
)
#: These put the code in a place of their own.
PLACE = re.compile(
    rf"{GIT}(?P<name>worktree\s+add|archive|apply|am|clone)(?=\s|$)(?P<rest>[^|]*)"
    r"|(?:^|\|)\s*patch\b(?P<patch>.*)|\bgh\s+pr\s+checkout(?P<pull>.*)|\bgh\s+repo\s+clone(?P<clone>.*)"
)
#: The second form is the argument list of a Python program.
SHOW = re.compile(
    r"\bgit\b(?P<where>[^|]{0,400}?)[\s,]\s*(?:show|cat-file)(?=[\s,])(?P<rest>[^|>]*)", re.DOTALL
)
#: GitHub serves a file of a commit too.
SERVED = re.compile(r"/contents/(?P<path>[^\s?,)]+)|/git/blobs/")
REF = re.compile(r"\bref=(?P<ref>[^\s&|,)]+)")
#: A text that puts code into a file, a variable, or a program: a redirection, a copy, a write of
#: Python, or one of the two patterns above.
TAKES = re.compile(
    r"(?:(?<![-=])>{1,2}(?!=)|\btee\b|\s-o\b)\s*(?!/dev/null|&)[^\s|;&><)]"
    r"|(?:^|[\s;&|(])(?:cp|mv|ln|rsync|install)\s|\bwrite_(?:text|bytes)\(|\.write(?:lines)?\("
    rf"|(?:^|[\s;&(])\w+=(?:\$\(|`)|{FROM_PIPE.pattern}|{RUNS_TEXT.pattern}",
    re.MULTILINE,
)
#: A session that goes to the author's checkout.
ENTERS = re.compile(r"\b(?:cd|pushd)\s+(?:\S*/)?tree(?:/\S*)?(?=[\s;&|)]|$)")
#: A text file that an interpreter gets as its program.
TEXT_RUN = re.compile(
    rf"{INTERPRETER}(?:[ \t]+-(?![cem]\b)\w+)*[ \t]+(?:(?:-[ \t]+)?<\s*)?[^\s|;&<>()]*"
    r"\.(?:md|jsonl?|txt|ya?ml|csv|log)(?=[\s;|)&]|$)"
)


class Judged(NamedTuple):
    """What the judged commit has and ``main`` has not."""

    paths: frozenset[str]
    lines: frozenset[str]
    main: str = ""


def _plain(text: str) -> str:
    """
    Returns:
        The text without quotes, escapes, and repeated spaces, which a shell command changes.
    """
    return re.sub(r"\s+", " ", _bare(text)).strip()


def _bare(text: str) -> str:
    """
    Returns:
        The text without quotes and escapes, with each line as it was.
    """
    return re.sub(r"[\"'\\]", "", text)


def judged(tree: Path, main: str, head: str) -> Judged:
    """Read the change of the judged commit from a checkout that has both commits.

    Returns:
        The changed paths, and each longer line that only the judged commit has.
    """
    text = process.check(
        ["git", "-C", str(tree), "diff", "-U0", "--no-renames", f"{main}...{head}"]
    )
    paths, rows, page = set(), [], False
    for row in text.splitlines():
        if row.startswith("+++ "):
            path = row.removeprefix("+++ b/")
            # A page holds no code. But it can name a command of ``main`` that the judge runs.
            page = TEXT_FILE.search(path) is not None
            if not page and path != row:
                paths.add(path)
        elif (row[:1] == "+" and not page) or (row[:1] == "-" and row[:4] != "--- "):
            rows.append(row)
    gone = {_plain(row[1:]) for row in rows if row.startswith("-")}
    new = {_plain(row[1:]) for row in rows if row.startswith("+")}
    lines = frozenset(line for line in new - gone if len(line) >= LINE)
    sha = process.check(["git", "-C", str(tree), "rev-parse", main]).strip()
    return Judged(frozenset(paths), lines, sha)


def _names(rest: str) -> list[str]:
    """
    Returns:
        The words of a git command that can name a commit or a path: no option, no redirection.
    """
    rest = re.sub(r"(?:^|\s)#.*", " ", rest)
    words = re.sub(r"[\d&]?>+\s*\S*|[()\[\],]", " ", rest).split(" -- ")[0].split()
    return [word for word in words if not word.startswith("-") and word not in {".", "&"}]


# The body of a heredoc that goes to a text file is the ruling itself, not a command.
NOTE = re.compile(
    r"(?P<head><<-?\s*[\"']?(?P<end>\w+)[\"']?[^\n]*)\n.*?^\s*(?P=end)\s*$",
    re.DOTALL | re.MULTILINE,
)
TEXT_FILE = re.compile(r"\.(?:md|jsonl?|txt|ya?ml|csv|log)\b(?!\.\w)")


def _without_notes(command: str) -> str:
    """Remove each heredoc body that the command writes to a text file.

    Returns:
        The command without these bodies. A body for a program or a script stays.
    """

    def cut(found: re.Match[str]) -> str:
        start = command.rfind("\n", 0, found.start()) + 1
        line = command[start : found.end("head")]
        return found["head"] if TEXT_FILE.search(line) and not RUN.search(line) else found[0]

    return NOTE.sub(cut, command)


def _main(name: str, sha: str) -> bool:
    """
    Returns:
        True when the name is ``main``. ``HEAD`` of the judge's own checkout is, until a contact.
    """
    return name in MAIN or (len(name) >= len("1234567") and sha.startswith(name))


def _files(text: str) -> Iterator[tuple[str, str | None]]:
    """
    Yields:
        The commit and the path of each file that the text prints. A blob of GitHub has no path.
    """
    served, first = list(SERVED.finditer(text)), REF.search(text)
    ends = [*(found.start() for found in served[1:]), len(text)]
    for found, end in zip(served, ends, strict=False):
        asked = REF.search(text, found.start(), end) or first
        yield asked["ref"] if asked else "main", found["path"]
    for shown in SHOW.finditer(text):
        home = not re.search(r"\s-C\b|,\s*-C\b", shown["where"])
        for ref, _, path in (word.partition(":") for word in _names(shown["rest"])):
            yield "main" if home and ref == "HEAD" else ref, path


class _Trail:
    """Whether the session had contact with the code of the judged commit."""

    def __init__(self, change: Judged) -> None:
        self.change = change
        self.contact = False

    def _pasted(self, text: str) -> bool:
        """
        Returns:
            True when the text holds a line that only the judged commit has.
        """
        flat = _plain(text)
        return any(line in flat for line in self.change.lines)

    def _other(self, ref: str, path: str) -> bool:
        """
        Returns:
            True when this file of this commit can differ from ``main``. An open name can.
        """
        changed = re.search(r"[${`*?]", path) is not None or path in self.change.paths
        return changed and not _main(ref, self.change.main)

    def _foreign(self, text: str) -> bool:
        """
        Returns:
            True when the text prints code that ``main`` does not have.
        """
        return any(path is None or self._other(ref, path) for ref, path in _files(text))

    def _placed(self, step: str) -> bool:
        """
        Returns:
            True when the step puts a commit that is not ``main`` into a checkout or a folder.
        """
        switch, place = SWITCH.search(step), PLACE.search(step)
        words = _names(switch["rest"]) if switch else []
        if place:
            names = _names(place["rest"] or "")
            # An archive can name paths after the commit. The last word of the others is a commit.
            words += (names[:1] if place["name"] == "archive" else names[-1:]) or ["?"]
        return not all(word == "HEAD" or _main(word, self.change.main) for word in words)

    def _takes(self, text: str) -> bool:
        """
        Returns:
            True when the text has the code, and puts it into a file, a variable, or a program.
        """
        # One step alone, because the words of the next step can hide its path. And the whole text,
        # because a list of arguments in Python can have more lines.
        shown = any(self._foreign(part) for part in (text, *text.split("\n")))
        return (shown or AUTHOR in text or self._pasted(text)) and TAKES.search(text) is not None

    def command(self, text: str) -> bool:
        """Follow one command of the session.

        Returns:
            True when the command may run code of the judged commit.
        """
        steps = STEP.split(re.sub(r"(?m)^\s*#.*$", "", _bare(_without_notes(text))))
        flat = "\n".join(steps)
        placed = any(self._placed(step) for step in steps)
        self.contact |= placed or ENTERS.search(flat) is not None or self._takes(flat)
        direct = any(RUN.search(step) and (AUTHOR in step or GRADER.search(step)) for step in steps)
        ran = RUN.search(flat) is not None and (self.contact or self._pasted(flat))
        return ran or direct or TEXT_RUN.search(flat) is not None

    def written(self, call: Item) -> None:
        """Remember a file that the session wrote, when it holds the code or a way to get it."""
        text = "\n".join(
            STEP.split(_bare(str(call.get("content") or call.get("new_string") or "")))
        )
        if not TEXT_FILE.search(str(call.get("file_path") or "")):
            self.contact |= self._pasted(text) or self._takes(text)


class _Calls:
    """The tool calls of one transcript. The same call can be there twice."""

    def __init__(self, rows: Iterable[str]) -> None:
        self.rows = rows
        self.unread = 0

    def __iter__(self) -> Iterator[Item]:
        """
        Yields:
            The input of each call, in order.
        """
        done = set()
        for row in filter(str.strip, self.rows):
            try:
                content = (json.loads(row).get("message") or {}).get("content")
            except (AttributeError, ValueError):
                self.unread += 1
                continue
            for block in content if isinstance(content, list) else ():
                if not isinstance(block, dict) or block.get("type") != "tool_use":
                    continue
                if block.get("id") not in done:
                    done.add(block.get("id"))
                    yield block.get("input") or {}


def foreign_runs(transcripts: Iterable[Iterable[str]], change: Judged) -> list[str]:
    """Read the transcripts of a session.

    Returns:
        Each command that may run code of the judged commit, and each part that this module cannot
        read. A person reads them.
    """
    hits, calls, trail = [], 0, _Trail(change)
    for rows in transcripts:
        found = _Calls(rows)
        for call in found:
            calls += 1
            text = str(call.get("command") or "")
            whole = text or str(call.get("content") or call.get("new_string") or "")
            if len(whole) > COMMAND_LIMIT:
                hits.append(hide(f"{LONG}{whole}")[:1500])
                continue
            if text and trail.command(text):
                hits.append(hide(f"{HIT}{text}")[:1500])
            if call.get("file_path"):
                trail.written(call)
        if found.unread:
            hits.append(f"{UNREAD}{found.unread}")
    return hits if calls else [*hits, NOTHING]
