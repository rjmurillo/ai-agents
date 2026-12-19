"""Find the file arguments that a shell command reads as content.

A Codex run has no skill tool. A skill starts when a command prints the
content of its `SKILL.md`. A listing or a test of the file (`ls`, `find`,
`test`, `stat`, `grep -l`) does not read it. This module splits a command into
simple commands, unwraps `bash -c` style wrappers, and keeps the arguments of
the programs that print file content.
"""

from __future__ import annotations

import json
import re
import shlex
from pathlib import PurePath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

READERS = frozenset({"cat", "sed", "head", "tail", "less", "more", "bat", "nl", "awk"})
SHELLS = frozenset({"sh", "bash", "zsh", "dash"})
WRAPPERS = frozenset({"env", "command", "time", "sudo", "nice"})
JOINER_CHARS = frozenset(";&|()")
MAX_DEPTH = 3
JS_COMMAND = re.compile(
    r"""\b(?:cmd|command|exec_command)\s*[:(]\s*(?P<q>["'`])(?P<body>(?:(?!(?P=q))[^\\]|\\.)*)(?P=q)"""
)


def _tokens(text: str) -> list[str]:
    lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def _lines(text: str) -> list[list[str]]:
    """Return the tokens of each line, or of the whole text when a quote spans lines.

    Returns:
        One token list per line. Empty when the text has an open quote.
    """
    try:
        return [_tokens(line) for line in text.splitlines()]
    except ValueError:
        return _whole(text)


def _whole(text: str) -> list[list[str]]:
    try:
        return [_tokens(text)]
    except ValueError:
        return []


def _split(tokens: list[str]) -> Iterator[list[str]]:
    segment: list[str] = []
    for token in tokens:
        if token and set(token) <= JOINER_CHARS:
            yield segment
            segment = []
        else:
            segment.append(token)
    yield segment


def _program(segment: list[str]) -> tuple[str, list[str]]:
    """Return the program name of a simple command and its arguments.

    Returns:
        The base name and the words after it. The name is empty for no program.
    """
    for index, word in enumerate(segment):
        name, _, _ = word.partition("=")
        if word in WRAPPERS or (name.isidentifier() and "=" in word):
            continue
        return PurePath(word).name, segment[index + 1 :]
    return "", []


def _script(args: list[str]) -> str:
    """Return the text after a `-c` style flag of a shell, or an empty string.

    Returns:
        The script text.
    """
    for index, arg in enumerate(args[:-1]):
        if arg.startswith("-") and not arg.startswith("--") and "c" in arg:
            return args[index + 1]
    return ""


def read_words(command: str, depth: int = 0) -> list[str]:
    """Return the arguments of every program in `command` that prints file content.

    Returns:
        The words, in command order.
    """
    found: list[str] = []
    for tokens in _lines(command):
        for segment in _split(tokens):
            program, args = _program(segment)
            if program in READERS:
                found.extend(args)
            elif program in SHELLS and depth < MAX_DEPTH:
                found.extend(read_words(_script(args), depth + 1))
    return found


def read_text(command: str) -> str:
    """Join the file arguments of the reading programs of `command`.

    Returns:
        The words as one text. Empty when no program reads content.
    """
    return " ".join(read_words(command))


def _js_string(body: str, quote: str) -> str:
    if quote == '"':
        try:
            return str(json.loads(f'"{body}"'))
        except ValueError:
            return body
    return body.replace(f"\\{quote}", quote)


def call_commands(call: str) -> list[str]:
    """Return the shell commands that a tool call runs.

    A JSON call gives its `cmd` or `command` field. Script text such as
    `tools.exec_command({cmd:"cat x"})` or `cmd("cat x")` gives each string
    literal that follows `cmd`, `command`, or `exec_command`. Any other text is one command.

    Returns:
        The command texts.
    """
    try:
        data = json.loads(call)
    except ValueError:
        data = None
    if isinstance(data, dict):
        command = data.get("cmd") or data.get("command")
        if isinstance(command, list):
            return [shlex.join(str(part) for part in command)]
        return [command] if isinstance(command, str) else []
    found = [_js_string(m.group("body"), m.group("q")) for m in JS_COMMAND.finditer(call)]
    return found or [call]


def read_call_text(call: str) -> str:
    """Join the file arguments that the commands of a tool call print.

    Returns:
        The words as one text.
    """
    return " ".join(read_text(command) for command in call_commands(call))
