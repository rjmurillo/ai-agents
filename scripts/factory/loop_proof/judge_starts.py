"""List everything that the sessions of a round started, for the person who reads it all.

``judge_origin.py`` finds the forms of a run that it knows. This list knows no forms. It holds each
step of each command, each file that a session wrote, and the input of each other call. A command
that is more than a row of plain steps stands there whole. The same text stands there once, with
the name of each run that has it.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

from scripts.factory.loop_proof.judge_origin import Calls

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from scripts.factory.loop_proof.fake_github.store import Item

#: A shell text with a part that is a program or a text of its own.
NESTED = re.compile(r"<<|`|[$<>]\(|\$'|(?:^|[\s;&|])[({]|(?:^|\s)#")
#: One step: words, quoted texts, escaped letters, and a redirection that has ``&`` in it.
STEP = re.compile(r"""(?:"(?:\\.|[^"\\])*"|'[^']*'|\\.|[<>]&|&>|[^;|&\n"'\\])+""", re.DOTALL)


def steps(command: str) -> list[str]:
    """
    Returns:
        The steps of a command. When something is left after the split, the whole command.
    """
    rest = STEP.sub("", command)
    if NESTED.search(command) or rest.strip(";|&\n"):
        return [command.strip()]
    return [step for step in (found.strip() for found in STEP.findall(command)) if step]


def _texts(call: Item) -> Iterator[str]:
    """
    Yields:
        What one call started, or its whole input when it is no command.
    """
    command = call.get("command")
    if isinstance(command, str):
        yield from steps(command)
    else:
        yield json.dumps(call, ensure_ascii=False, sort_keys=True)


def starts(out: Path) -> dict[str, list[str]]:
    """Read the kept transcripts of a round.

    Returns:
        Each text, in the order of the first run that has it, with the names of all its runs. A
        transcript with a row that nobody can read, and a run without a call, stand there too.
    """
    found: dict[str, list[str]] = {}

    def note(text: str, run: str) -> None:
        runs = found.setdefault(text, [])
        if run not in runs:
            runs.append(run)

    names = {path.name for path in out.glob("logs/*")} | {path.stem for path in out.glob("*.json")}
    for name in sorted(names):
        calls = 0
        for path in sorted(out.glob(f"logs/{name}/projects/**/*.jsonl")):
            rows = Calls(path.read_text(encoding="utf-8").split("\n"))
            for call in rows:
                calls += 1
                for text in _texts(call):
                    note(text, name)
            if rows.unread:
                note(f"NOT READ: {rows.unread} rows of {path.name}", name)
        if not calls:
            note("NOT READ: no call of this run is kept", name)
    return found


def _shown(text: str) -> str:
    """
    Returns:
        The text with an indent on each line, so that none looks like a line of this list. A sign
        that a terminal does not print, or that moves the text, stands there as its code.
    """
    signs = (c if c.isprintable() or c in "\n\t" else ascii(c)[1:-1] for c in text)
    return "  " + "".join(signs).replace("\n", "\n  ")


def listed(out: Path) -> Iterator[str]:
    """
    Yields:
        One line with the runs, and then the text below it.
    """
    for text, runs in starts(out).items():
        yield f"## {len(runs)}: {' '.join(runs)}"
        yield _shown(text)
