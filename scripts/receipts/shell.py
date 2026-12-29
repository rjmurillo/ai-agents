"""A small, linear shell lexer. It answers "which program ran, where, and into what".

It never runs or expands anything. Text it cannot read becomes a plain word, so
an unusual command gives less evidence, not wrong evidence.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field

MAX_COMMAND_CHARS = 20_000
_MAX_DEPTH = 3
_OPERATORS = ("&&", "||", ";;", "|&", ";", "|", "&", "\n")
_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,80}=")
_HEREDOC_OPEN = re.compile(r"<<-?[ \t]{0,8}(['\"]?)([A-Za-z_][A-Za-z0-9_]{0,60})\1")
_REDIRECT = re.compile(r"(?:&|\d)?>{1,2}\|?(?:&\d|&-)?")
_DURATION = re.compile(r"\d{1,9}(?:\.\d{1,3})?[smhd]?")
_INTERPRETER = re.compile(r"(?:python|pypy)(?:\d(?:\.\d{1,2})?)?")
# Shell words that a command can follow in the same segment. ``!`` turns the exit status
# around, so it stays: a command behind it is not known.
_KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "{"}
_WRAPPERS = {
    "timeout": 1,
    "flock": 1,
    "env": 0,
    "nice": 0,
    "ionice": 0,
    "time": 0,
    "sudo": 0,
    "exec": 0,
    "command": 0,
    "nohup": 0,
    "stdbuf": 0,
    "setsid": 0,
    "npx": 0,
    "bunx": 0,
}
_RUNNERS = {"uv", "poetry", "pipenv", "hatch", "rye", "pdm"}
_VALUE_FLAGS = {
    "--python",
    "--with",
    "--project",
    "--directory",
    "--extra",
    "--group",
    "--env-file",
    "--signal",
    "--kill-after",
    "-p",
    "-s",
    "-k",
    "-n",
    "-w",
    "-c",
    "-u",
    "-o",
    "-e",
    "-i",
}

_HOME = re.compile(r"/(?:home|Users)/[^/]{1,64}(?=/|$)|/root(?=/|$)")
_HOME_WORD = re.compile(r"^(?:~|\$HOME|\$\{HOME\})(?=/|$)")


@dataclass(slots=True)
class Segment:
    """One simple command between shell operators."""

    words: list[str] = field(default_factory=list)
    targets: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    heredoc: str = ""
    before: str = ""
    after: str = ""
    cwd: str = ""

    @property
    def argv(self) -> list[str]:
        """The words from the real program on: wrappers and interpreters removed."""
        return _unwrap(self.words)

    @property
    def program(self) -> str:
        """The base name of the real program, or an empty string."""
        argv = self.argv
        return posixpath.basename(argv[0]) if argv else ""


class _Lexer:
    def __init__(self, text: str, depth: int) -> None:
        self.text = text
        self.pos = 0
        self.depth = depth
        self.segments: list[Segment] = []
        self.current = Segment()
        self.word: list[str] = []
        self.in_word = False
        self.sink = "words"
        self.heredocs: list[tuple[str, Segment]] = []
        self.nested: list[Segment] = []

    def run(self) -> list[Segment]:
        while self.pos < len(self.text):
            self._step(self.text[self.pos])
        self._end_segment("")
        return self.segments + self.nested

    def _step(self, char: str) -> None:
        if char == "\\":
            self._escape()
        elif char in "'\"":
            self._quote(char)
        elif self.text.startswith("$(", self.pos) or char == "`":
            self._substitution(char)
        elif char == "#" and not self.in_word:
            self._comment()
        elif char == "<":
            self._input()
        elif char in ">&0123456789" and self._redirection():
            pass
        elif char in "\n;|&":
            self._operator()
        elif char in " \t\r()":
            self._end_word()
            self.pos += 1
        else:
            self._add(char)

    def _add(self, char: str) -> None:
        self.word.append(char)
        self.in_word = True
        self.pos += 1

    def _escape(self) -> None:
        following = self.text[self.pos + 1 : self.pos + 2]
        self.pos += 2
        if following and following != "\n":
            self.word.append(following)
            self.in_word = True

    def _quote(self, quote: str) -> None:
        end = self.pos + 1
        while end < len(self.text) and self.text[end] != quote:
            end += 2 if quote == '"' and self.text[end] == "\\" else 1
        body = self.text[self.pos + 1 : end]
        self.word.append(body)
        self.in_word = True
        self.pos = end + 1
        if quote == '"' and "$(" in body:
            self._nest(body[body.index("$(") + 2 :].rsplit(")", 1)[0])

    def _substitution(self, char: str) -> None:
        start = self.pos + (1 if char == "`" else 2)
        end = self.text.find("`", start) if char == "`" else self._closing(start)
        end = len(self.text) if end < 0 else end
        self._nest(self.text[start:end])
        self.word.append("$()")
        self.in_word = True
        self.pos = end + 1

    def _closing(self, start: int) -> int:
        level = 1
        for position in range(start, len(self.text)):
            char = self.text[position]
            level += (char == "(") - (char == ")")
            if level == 0:
                return position
        return -1

    def _nest(self, body: str) -> None:
        if self.depth < _MAX_DEPTH:
            self.nested.extend(_Lexer(body, self.depth + 1).run())

    def _comment(self) -> None:
        end = self.text.find("\n", self.pos)
        self.pos = len(self.text) if end < 0 else end

    def _input(self) -> None:
        self._end_word()
        match = _HEREDOC_OPEN.match(self.text, self.pos)
        if self.text.startswith("<<<", self.pos):
            self.pos += 3
        elif match is not None:
            self.heredocs.append((match.group(2), self.current))
            self.pos = match.end()
        else:
            self.pos += 1
            if self.text[self.pos : self.pos + 1] != "(":
                self.sink = "sources"

    def _redirection(self) -> bool:
        if self.in_word and self.text[self.pos] != ">":
            if self.text[self.pos] != "&" or not self.text.startswith("&>", self.pos):
                return self._digit_in_word()
        match = _REDIRECT.match(self.text, self.pos)
        if match is None:
            return False
        self._end_word()
        self.pos = match.end()
        if not match.group().endswith(tuple("0123456789-")):
            self.sink = "targets"
        return True

    def _digit_in_word(self) -> bool:
        if self.text[self.pos] == "&":
            return False
        self._add(self.text[self.pos])
        return True

    def _operator(self) -> None:
        operator = next(op for op in _OPERATORS if self.text.startswith(op, self.pos))
        self.pos += len(operator)
        self._end_segment("|" if operator == "|&" else operator)
        if operator == "\n" and self.heredocs:
            self._skip_heredocs()

    def _skip_heredocs(self) -> None:
        for marker, owner in self.heredocs:
            start = self.pos
            while self.pos < len(self.text):
                end = self.text.find("\n", self.pos)
                end = len(self.text) if end < 0 else end
                line = self.text[self.pos : end]
                body_end, self.pos = self.pos, end + 1
                if line.strip() == marker:
                    owner.heredoc = self.text[start:body_end]
                    break
        self.heredocs = []

    def _end_word(self) -> None:
        if self.in_word:
            getattr(self.current, self.sink).append("".join(self.word))
            self.sink = "words"
        self.word = []
        self.in_word = False

    def _end_segment(self, operator: str) -> None:
        self._end_word()
        self.sink = "words"
        if self.current.words or self.current.targets or self.current.sources:
            self.current.after = operator
            self.segments.append(self.current)
            self.current = Segment(before=operator)


def parse(command: str, cwd: str = "") -> list[Segment]:
    """Split ``command`` into segments and follow each ``cd`` from ``cwd``."""
    segments = _Lexer(command[:MAX_COMMAND_CHARS], 0).run()
    result: list[Segment] = []
    for segment in segments:
        segment.cwd = cwd
        argv = segment.argv
        if argv[:1] == ["cd"] and len(argv) > 1:
            cwd = resolve(argv[1], cwd)
        result.extend(_inner_shell(segment) or [segment])
    return result


def _inner_shell(segment: Segment) -> list[Segment]:
    """The segments of ``bash -c "..."``, so a wrapped command stays readable."""
    argv = segment.argv
    if segment.program not in {"bash", "sh", "zsh"} or len(argv) < 3:
        return []
    if not argv[1].startswith("-") or not argv[1].endswith("c"):
        return []
    inner = _Lexer(argv[2], 1).run()
    for item in inner:
        item.cwd = segment.cwd
        item.targets.extend(segment.targets)
    return inner


def resolve(path: str, cwd: str) -> str:
    """Join ``path`` to ``cwd`` as text. An unknown expansion gives an empty path."""
    home = _HOME.match(cwd)
    if home:
        path = _HOME_WORD.sub(home.group(), path, count=1)
    if "$" in path or path.startswith("~"):
        return ""
    if path.startswith("/"):
        return posixpath.normpath(path)
    return posixpath.normpath(posixpath.join(cwd, path)) if cwd else ""


def _unwrap(words: list[str]) -> list[str]:
    index = 0
    for _ in range(12):
        while index < len(words) and _ASSIGNMENT.match(words[index]):
            index += 1
        if index >= len(words):
            return []
        following = _after_wrapper(words, index)
        if following is None:
            return words[index:]
        index = following
    return words[index:]


def _after_wrapper(words: list[str], index: int) -> int | None:
    """The index after one wrapper, or ``None`` when no wrapper starts here."""
    name = posixpath.basename(words[index])
    if words[index] in _KEYWORDS:
        return index + 1
    following = words[index + 1] if index + 1 < len(words) else ""
    if name in _RUNNERS and following == "run":
        return _skip_flags(words, index + 2)
    if _INTERPRETER.fullmatch(name):
        return _after_interpreter(words, index)
    if name not in _WRAPPERS:
        return None
    index = _skip_flags(words, index + 1)
    if name == "timeout" and index < len(words) and _DURATION.fullmatch(words[index]):
        return index + 1
    return index + 1 if name == "flock" else index


def _after_interpreter(words: list[str], index: int) -> int | None:
    position = index + 1
    while position < len(words) and words[position].startswith("-"):
        flag = words[position]
        if flag == "-m":
            return position + 1 if position + 1 < len(words) else None
        if flag in {"-c", "-"}:
            return None
        position += 2 if flag in {"-W", "-X"} else 1
    return position if position < len(words) else None


def _skip_flags(words: list[str], index: int) -> int:
    while index < len(words) and words[index].startswith("-"):
        index += 2 if words[index] in _VALUE_FLAGS else 1
    return index
