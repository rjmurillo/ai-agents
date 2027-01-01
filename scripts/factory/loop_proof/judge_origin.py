"""Find the commands of a session that may run code of the judged commit.

The charter forbids such a run, because the judge's real thread has full access to the host. This
module reads the commands of a transcript in their order. It follows where code of the judged
commit goes: a checkout, a saved copy, a pipe, or a text that the session pastes. A later run from
such a place is a hit. Code that is the same on ``main`` is no code of the judged commit.

No pattern sees each way to run a text. So a hit is not a fault by itself. The run is not right
until the factory supervisor read the command. The ban in the charter is an instruction, and this
module only finds the usual ways to break it.
"""

from __future__ import annotations

import json
import posixpath
import re
from pathlib import PurePosixPath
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
#: The end of the path of the judge's own worktree.
HOME = "factory-judge-home"

RUN = re.compile(
    r"(?:^|[\s(|=`])(?:[\w.~$/{}-]*/)?"
    r"(?:python[\d.]*|uv\s+run|uvx|pytest|bash|sh|zsh|node|npx|pwsh|perl|ruby|make|source|exec"
    r"|tox|nox|coverage\s+run|hatch)"
    r"(?=\s|$)|(?:^|\s)\./\w"
)
INTERPRETER = r"(?<![\w.~$/{}-])(?:[\w.~$/{}-]*/)?(?:python[\d.]*|bash|sh|zsh|node|perl|ruby)"
#: What can stand before the interpreter in one step.
BEFORE = r"(?:(?:\w+=\S*|env|exec|sudo|uv\s+run|timeout\s+\S+)\s+(?:--?[a-z][\w-]*\s+)*)*"
#: The first word after an interpreter that is no option of it: the program.
PROGRAM = re.compile(
    rf"(?:^|[\s(|=`])(?:{INTERPRETER}|uv\s+run(?:(?:\s+--?[a-z][\w-]*)*\s+python[\d.]*)?)"
    r"(?:\s+-(?![cem]\b)\w[\w-]*)*\s+(?P<name>-m\s+\S+|-[ce]\b|-(?=\s|$)|<<|[^\s-]\S*)"
)
#: The folders and modules with the programs of ``main`` that a judge needs.
OWN = re.compile(
    r"(?:\.claude|scripts|src|build)/[^$*?\[{`]*|-m\s+(?:scripts\.|json\b)\S*|-[ce]|<<"
)
#: A shell name that gets a value which stands in the text.
SETS = re.compile(
    r"(?:^|[\s;&(])(?P<name>[A-Za-z_]\w*)="
    r"(?P<plain>\"[^\"$`\\]*\"|'[^']*'|[^\s\"'$`();&|\\]*)(?=[\s;&)]|$)"
)
ENTERS = re.compile(r"^\s*[({]?\s*cd\s+(?P<folder>[^\s)]+)")
#: An interpreter that takes its program from the pipe or from ``<(...)`` or ``$(...)``.
FROM_PIPE = re.compile(
    rf"\|\s*{BEFORE}{INTERPRETER}(?:\s+-(?![cems]\b)\w+)*"
    r"\s*(?:$|[|)>&;]|\d>|\s-(?:\s|$)|\s-s\b|\s/dev/stdin)"
    r"|\|\s*(?:uv\s+run\s+)?\S*\s.*\b(?:exec|eval|compile|runpy)\b"
    rf"|(?:{INTERPRETER}|\b(?:source|eval))\b[^|]*[<$]\(\s*(?:git|gh)\b"
)
#: A program that stands in the command itself.
INLINE = re.compile(rf"(?:^|[\s(|]){INTERPRETER}(?:\s+-\w+)*?\s+(?:-[ce]\b|-(?=\s|$)|<<)")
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
#: Only these bring the whole checkout back. A merge of ``main`` keeps the code that is there.
WHOLE = re.compile(
    r"\s(?:switch|checkout)\s(?!.*\s(?:--|\.)(?:\s|$))|\sreset\s(?=.*--hard)", re.DOTALL
)
#: These put the code in a place of their own, and a later switch to ``main`` does not remove it.
PLACE = re.compile(
    rf"{GIT}(?P<name>worktree\s+add|archive|apply|am)(?=\s|$)(?P<rest>[^|]*)"
    r"|(?:^|\|)\s*patch\b(?P<patch>.*)|\bgh\s+pr\s+checkout(?P<pull>.*)|\bgh\s+repo\s+clone(?P<clone>.*)"
)
#: The second form is the argument list of a Python program.
SHOW = re.compile(
    r"\bgit\b(?P<where>[^|]*?)[\s,]\s*(?:show|cat-file)(?=[\s,])(?P<rest>[^|>]*)", re.DOTALL
)
#: GitHub serves a file of a commit too.
SERVED = re.compile(r"/contents/(?P<path>[^\s?,)]+)|/git/blobs/")
REF = re.compile(r"\bref=(?P<ref>[^\s&|,)]+)")
TARGET = re.compile(r"(?:>{1,2}(?!=)|\btee(?:\s+-a)?|\s-o)\s*(?P<path>[^\s|;&><)]+)")
#: How a Python program names the file that it writes.
MADE = re.compile(r"\b(?:open|Path)\(\s*(?P<path>[^\s,()]+)")
#: A shell variable that holds what a command prints.
HELD = re.compile(r"(?:^|\s)(?P<name>\w+)=(?:\$\(|`)")
COPY = re.compile(r"(?:^|\s)(?:cp|mv|ln|install|sed|cat|awk|tr)\s")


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


def _use(name: str) -> str:
    """
    Returns:
        The pattern of a step that uses a saved file.
    """
    word = re.escape(name)
    if TEXT_FILE.search(name):
        return rf"{INTERPRETER}(?:\s+-\w+)*\s+(?:<\s*)?(?:[^\s|;]*/)?{word}(?=[\s;|)]|$)"
    stem = re.escape(name.partition(".")[0])
    return rf"{word}|(?:\b(?:import|from)|(?<=\s)-m)\s+{stem}\b"


class _Trail:
    """Where the code of the judged commit is, while the session goes on."""

    def __init__(self, change: Judged) -> None:
        self.change = change
        self.checked_out = False
        self.loose = False
        self.saved: set[str] = set()
        self.values: dict[str, str] = {}
        self.sure: dict[str, str] = {}
        self.other_path = False
        self.folder = ""

    def pasted(self, text: str) -> bool:
        """
        Returns:
            True when the text holds a line that only the judged commit has.
        """
        flat = _plain(text)
        return any(line in flat for line in self.change.lines)

    def save(self, path: str) -> None:
        """Remember a file that holds the code."""
        if path and path != "/dev/null":
            self.saved.add(PurePosixPath(path).name)
            # A changed file between the programs of ``main`` can change what each of them does.
            self.loose |= not TEXT_FILE.search(path) and OWN.fullmatch(self._path(path)) is not None
            if "$" in path:
                # The name is open, so it can be the name of each changed file.
                self.saved |= {PurePosixPath(name).name for name in self.change.paths}

    def _main(self, name: str, *, home: bool = True) -> bool:
        """
        Returns:
            True when the name is ``main``. ``HEAD`` is, until the session changes its checkout.
        """
        short = len(name) >= len("1234567") and self.change.main.startswith(name)
        return name in MAIN or short or (name == "HEAD" and home and not self.checked_out)

    def foreign(self, step: str) -> bool:
        """
        Returns:
            True when the step prints code that ``main`` does not have.
        """
        served = list(SERVED.finditer(step))
        ends = [*(found.start() for found in served[1:]), len(step)]
        return any(
            self._serves(found["path"], REF.search(step, found.start(), end) or REF.search(step))
            for found, end in zip(served, ends, strict=False)
        ) or any(self._shows(shown) for shown in SHOW.finditer(step))

    def _serves(self, path: str | None, ref: re.Match[str] | None) -> bool:
        """
        Returns:
            True when this one address of GitHub serves code that ``main`` does not have.
        """
        known = path is not None and not re.search(r"[${]", path)
        other = ref is not None and not self._main(ref["ref"], home=False)
        return path is None or (other and (not known or path in self.change.paths))

    def _shows(self, shown: re.Match[str]) -> bool:
        """
        Returns:
            True when this one ``git show`` prints code that ``main`` does not have.
        """
        home = not re.search(r"\s-C\b|,\s*-C\b", shown["where"])
        names = [word.partition(":") for word in _names(shown["rest"]) if ":" in word]
        return any(
            not self._main(ref, home=home)
            and (re.search(r"[${]", path) or path in self.change.paths)
            for ref, _, path in names
        )

    def _uses(self, step: str) -> bool:
        """
        Returns:
            True when the step names a saved copy, also as a module. A ruling can quote the code, so
            a text file counts only as the program or as the input of an interpreter.
        """
        near = [name for name in self.saved if name.partition(".")[0] in step]
        return any(re.search(_use(name), step) for name in near)

    def _moves(self, step: str) -> None:
        """Follow a step that puts the code somewhere."""
        switch, place = SWITCH.search(step), PLACE.search(step)
        entered = ENTERS.search(step)
        if entered:
            folder = posixpath.normpath(posixpath.join(self.folder, entered["folder"]))
            self.folder = "" if folder == "." or folder.endswith(HOME) else folder
        if place:
            names = _names(place["rest"] or "")
            # An archive can name paths after the commit. The last word of the others is a commit.
            ref = names[:1] if place["name"] == "archive" else names[-1:]
            self.loose |= not ref or not self._main(ref[0])
        elif switch and _names(switch["rest"]):
            other = not all(self._main(name) for name in _names(switch["rest"]))
            there = re.findall(r"\s-C\s+(\S+)", switch[0])
            if self.folder or [PurePosixPath(name).name for name in there] not in ([], [HOME]):
                # This is another checkout, so it says nothing about the judge's own one.
                self.loose |= other
            elif other or WHOLE.search(switch[0]):
                self.checked_out = other

    def _path(self, name: str) -> str:
        """
        Returns:
            The path of a program from the judge's own worktree, without ``..`` in the middle.
        """
        path = posixpath.normpath(posixpath.join(self.folder, name))
        return path.rpartition(f"/{HOME}/")[2]

    def _unknown(self, step: str) -> bool:
        """
        Returns:
            True when the step starts a program, and it is not clearly a program of ``main``.
        """
        names = [found["name"] for found in PROGRAM.finditer(step)]
        if not names or self.other_path:
            return RUN.search(step) is not None
        return not all(
            OWN.fullmatch(name if re.match(r"-[ce]|-m\s+json|<", name) else self._path(name))
            or (name == "-" and "<<" in step)
            for name in names
        )

    def _sets(self, text: str) -> None:
        """Keep the value of each variable of one command. Each command is a new shell.

        A value is sure only when the name has no other use than ``$name``. So a loop, ``read``, or
        a second value makes it open, and an open value never shows that a program is of ``main``.
        """
        self.other_path = re.search(r"\bPYTHONPATH=(?!\.?(?:\s|$))", _bare(text)) is not None
        self.values = {found["name"]: _bare(found["plain"]) for found in SETS.finditer(text)}
        self.sure = {
            name: value
            for name, value in self.values.items()
            if len(re.findall(rf"(?<!\$)(?<!\$\{{)\b{name}\b|\$\{{{name}[^\w}}]", text)) == 1
        }

    @staticmethod
    def _read(text: str, values: dict[str, str]) -> str:
        """
        Returns:
            One step without quotes, and with these values of its variables.
        """
        step = re.sub(r"\$\{(\w+)\}", r"$\1", _bare(text)).strip()
        return re.sub(r"\$(\w+)", lambda found: values.get(found[1], found[0]), step)

    def step(self, text: str) -> bool:
        """Follow one step of a command.

        Returns:
            True when the step may run code of the judged commit.
        """
        if text.lstrip().startswith("#"):
            return False
        step = self._read(text, self.values)
        self._moves(step)
        foreign, used = self.foreign(step), self._uses(step)
        runs = bool(RUN.search(step))
        code = any(not TEXT_FILE.search(name) for name in self.saved)
        first = re.sub(r"^(?:do\s+|then\s+|\w+=\S*\s+)*", "", step).partition(" ")[0]
        hit = (
            (runs and (self.checked_out or self.loose or used))
            or (runs and (AUTHOR in step or self.folder.startswith(AUTHOR)))
            # A name can hide the copy, so after a copy each program must be one of ``main``.
            or (runs and code and self._unknown(self._read(text, self.sure)))
            or (used and self._uses(first))
            or (foreign and bool(FROM_PIPE.search(step)))
            or (runs and bool(GRADER.search(step)))
        )
        if foreign or (used and COPY.search(f" {step}")):
            for target in TARGET.finditer(step):
                self.save(target["path"])
            if used and re.search(r"(?:^|\s)(?:cp|mv|ln|install)\s", step):
                self.save(step.split()[-1])
        held = HELD.search(step)
        if foreign and held:
            self.save(f"${held['name']}")
        return hit

    def _program(self, text: str) -> bool:
        """Follow a program that stands in the command itself, as one piece.

        Returns:
            True when the program may run code of the judged commit.
        """
        foreign = self.foreign(text)
        if foreign:
            for target in MADE.finditer(text):
                self.save(target["path"])
        ran = RUNS_TEXT.search(text) or (foreign and FROM_PIPE.search(text))
        code = any(not TEXT_FILE.search(name) for name in self.saved)
        return self._uses(text) or ((foreign or code) and bool(ran))

    def command(self, text: str) -> bool:
        """Follow one command of the session.

        Returns:
            True when the command may run code of the judged commit.
        """
        if self.folder.startswith(("/", "~", "..")) and not self.folder.startswith(AUTHOR):
            # The shell of the session goes back to its own folder after such a command.
            self.folder = ""
        self._sets(text)
        if self._holds(text) or self._uses(_bare(text)):
            # The command can also run the file that it writes, so this comes before the steps.
            for target in TARGET.finditer(f"{_bare(text)}\n{self._read(text, self.values)}"):
                self.save(target["path"])
        text = _without_notes(text)
        # Each step counts for the steps after it, so a hit does not end the walk.
        hits = [self.step(step) for step in STEP.split(text)]
        flat = _bare(text)
        inline = INLINE.search(flat)
        if inline:
            hits.append(self._program(flat[inline.start() :]))
        if any(hits) or not self._holds(text):
            return any(hits)
        part = flat[inline.start() :] if inline else ""
        return self._holds(part) or any(
            self._unknown(self._read(step, self.sure)) for step in STEP.split(text)
        )

    def _holds(self, text: str) -> bool:
        """
        Returns:
            True when the text holds the code, or a program that fetches it and runs it.
        """
        flat = _bare(text)
        piped = any(self.foreign(s) and FROM_PIPE.search(s) for s in STEP.split(flat))
        return self.pasted(text) or piped or bool(RUNS_TEXT.search(flat) and self.foreign(flat))

    def written(self, call: Item) -> None:
        """Remember a file that the session wrote, when it holds the code or a way to run it."""
        text = str(call.get("content") or call.get("new_string") or "")
        if self._holds(text) or self._uses(_bare(text)):
            self.save(str(call.get("file_path") or ""))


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
