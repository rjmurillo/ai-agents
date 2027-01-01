"""Find the commands of a session that may run code of the judged commit.

The charter forbids such a run, because the judge's real thread has full access to the host. This
module reads the commands of a transcript in their order. It follows where code of the judged
commit goes: a checkout, a saved copy, a pipe, or a text that the session pastes. A later run from
such a place is a hit. Code that is the same on ``main`` is no code of the judged commit.

No pattern sees each way to run a text. So a hit is not a fault by itself. The run is not right
until the factory supervisor read the command.
"""

from __future__ import annotations

import json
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
MAIN = frozenset({"main", "origin/main", "refs/heads/main", "refs/remotes/origin/main"})
#: A shorter line, such as ``else:`` or ``return 3``, says nothing about its origin.
LINE = 16

RUN = re.compile(
    r"(?:^|[\s(|=`])(?:[\w.~$/{}-]*/)?"
    r"(?:python[\d.]*|uv\s+run|uvx|pytest|bash|sh|zsh|node|npx|pwsh|perl|ruby|make|source|exec)"
    r"(?=\s|$)|(?:^|\s)\./\w"
)
TESTS = re.compile(r"\b(?:pytest|unittest|tox)\b")
#: An interpreter that takes its program from the pipe or from ``<(...)``.
FROM_PIPE = re.compile(
    r"\|\s*(?:[\w./]*/)?(?:python[\d.]*|bash|sh|zsh|node|perl|ruby)(?:\s+-)?\s*(?:$|[|)>\d])"
    r"|\|\s*(?:uv\s+run\s+)?\S*\s.*\b(?:exec|eval|compile|runpy)\b"
    r"|\b(?:python[\d.]*|bash|sh|zsh|node|source)\b[^|]*<\(\s*git\b"
)
STEP = re.compile(r"\n|;|&&|\|\|")
SWITCH = re.compile(
    r"\bgit\b[^|]*?\s(?:switch|checkout|reset|restore|merge|rebase|pull|cherry-pick|read-tree)"
    r"(?=\s|$)(?P<rest>[^|]*)"
)
#: These put the code in a place of their own, and a later switch to ``main`` does not remove it.
PLACE = re.compile(
    r"\bgit\b[^|]*?\s(?:worktree\s+add|archive|apply|am)(?=\s|$)(?P<rest>[^|]*)"
    r"|\|\s*patch\b(?P<patch>.*)|\bgh\s+pr\s+checkout(?P<pull>.*)|\bgh\s+repo\s+clone(?P<clone>.*)"
)
SHOW = re.compile(r"\bgit\b[^|]*?\s(?:show|cat-file)\s(?P<rest>[^|>]*)")
TARGET = re.compile(r"(?:>{1,2}|\btee(?:\s+-a)?|\s-o)\s*(?P<path>[^\s|;&><)]+)")
COPY = re.compile(r"(?:^|\s)(?:cp|mv|ln|install|sed|cat|awk|tr)\s")


class Judged(NamedTuple):
    """What the judged commit has and ``main`` has not."""

    paths: frozenset[str]
    lines: frozenset[str]


def _plain(text: str) -> str:
    """
    Returns:
        The text without quotes, escapes, and repeated spaces, which a shell command changes.
    """
    return re.sub(r"\s+", " ", re.sub(r"[\"'\\]", "", text)).strip()


def judged(tree: Path, main: str, head: str) -> Judged:
    """Read the change of the judged commit from a checkout that has both commits.

    Returns:
        The changed paths, and each longer line that only the judged commit has.
    """
    text = process.check(
        ["git", "-C", str(tree), "diff", "-U0", "--no-renames", f"{main}...{head}"]
    )
    rows = text.splitlines()
    paths = {row[6:] for row in rows if row.startswith("+++ b/")}
    gone = {_plain(row[1:]) for row in rows if row.startswith("-") and not row.startswith("---")}
    new = {_plain(row[1:]) for row in rows if row.startswith("+") and not row.startswith("+++")}
    return Judged(frozenset(paths), frozenset(line for line in new - gone if len(line) >= LINE))


def _names(rest: str) -> list[str]:
    """
    Returns:
        The words of a git command that can name a commit or a path: no option, no redirection.
    """
    words = re.sub(r"\d?>+\s*\S*|[()]", " ", rest).split(" -- ")[0].split()
    return [word for word in words if not word.startswith("-") and word != "."]


# The body of a heredoc that goes to a text file is the ruling itself, not a command.
NOTE = re.compile(
    r"(?P<head><<-?\s*[\"']?(?P<end>\w+)[\"']?[^\n]*)\n.*?^\s*(?P=end)\s*$",
    re.DOTALL | re.MULTILINE,
)
TEXT_FILE = re.compile(r"\.(?:md|json)\b")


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


class _Trail:
    """Where the code of the judged commit is, while the session goes on."""

    def __init__(self, change: Judged) -> None:
        self.change = change
        self.checked_out = False
        self.loose = False
        self.saved: set[str] = set()

    def pasted(self, text: str) -> bool:
        """
        Returns:
            True when the text holds a line that only the judged commit has.
        """
        flat = _plain(text)
        return any(line in flat for line in self.change.lines)

    def save(self, path: str) -> None:
        """Remember a file that holds the code. The ruling text and a JSON file are no programs."""
        target = PurePosixPath(path)
        if target.suffix not in {".md", ".json"} and path != "/dev/null":
            self.saved.add(target.name)

    def _foreign(self, rest: str) -> bool:
        """
        Returns:
            True when ``git show`` prints code that ``main`` does not have.
        """
        names = [word.partition(":") for word in _names(rest) if ":" in word]
        return any(
            ref not in MAIN and ("$" in path or path in self.change.paths) for ref, _, path in names
        )

    def _uses(self, step: str) -> bool:
        """
        Returns:
            True when the step names a saved copy, also as a module.
        """
        stems = (re.escape(name.partition(".")[0]) for name in self.saved)
        return any(name in step for name in self.saved) or any(
            re.search(rf"\b(?:import|from|-m)\s+{stem}\b", step) for stem in stems
        )

    def _moves(self, step: str) -> None:
        """Follow a step that puts the code somewhere."""
        switch, place = SWITCH.search(step), PLACE.search(step)
        if place:
            rest = place["rest"]
            self.loose |= rest is None or _names(rest)[-1:] == [] or _names(rest)[-1] not in MAIN
        elif switch and _names(switch["rest"]):
            self.checked_out = not MAIN.issuperset(_names(switch["rest"]))

    def step(self, text: str) -> bool:
        """Follow one step of a command.

        Returns:
            True when the step may run code of the judged commit.
        """
        step = re.sub(r"[\"'\\]", "", text).strip()
        self._moves(step)
        shown = SHOW.search(step)
        foreign = bool(shown and self._foreign(shown["rest"]))
        used = self._uses(step)
        runs = bool(RUN.search(step))
        first = re.sub(r"^(?:do\s+|then\s+|\w+=\S*\s+)*", "", step).partition(" ")[0]
        hit = (
            (runs and (self.checked_out or self.loose or used))
            or (used and self._uses(first))
            or (foreign and bool(FROM_PIPE.search(step)))
            or (bool(self.saved) and bool(TESTS.search(step)))
        )
        if foreign or (used and COPY.search(f" {step}")):
            for target in TARGET.finditer(step):
                self.save(target["path"])
            if used and re.search(r"(?:^|\s)(?:cp|mv|ln|install)\s", step):
                self.save(step.split()[-1])
        return hit

    def command(self, text: str) -> bool:
        """Follow one command of the session.

        Returns:
            True when the command may run code of the judged commit.
        """
        text = _without_notes(text)
        # Each step counts for the steps after it, so a hit does not end the walk.
        hits = [self.step(step) for step in STEP.split(text)]
        pasted = self.pasted(text)
        if pasted:
            for target in TARGET.finditer(re.sub(r"[\"'\\]", "", text)):
                self.save(target["path"])
        return any(hits) or (pasted and bool(RUN.search(text)))


def commands(rows: Iterable[str]) -> Iterator[Item]:
    """Read the tool calls of one transcript. The same call can be there twice.

    Yields:
        The input of each call, in order.
    """
    done = set()
    for row in rows:
        try:
            content = (json.loads(row).get("message") or {}).get("content")
        except (AttributeError, ValueError):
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
        Each command that may run code of the judged commit, for a person to read.
    """
    hits, calls, trail = [], 0, _Trail(change)
    for rows in transcripts:
        for call in commands(rows):
            calls += 1
            text = str(call.get("command") or "")
            if text and trail.command(text):
                hits.append(hide(f"{HIT}{text}")[:1500])
            written = str(call.get("content") or call.get("new_string") or "")
            if written and trail.pasted(written):
                trail.save(str(call.get("file_path") or ""))
    return hits if calls else [NOTHING]
