"""A small, linear shell lexer. It answers "which program ran, where, and into what".

It never runs or expands anything. Text it cannot read becomes a plain word, so
an unusual command gives less evidence, not wrong evidence.
"""

from __future__ import annotations

import posixpath
import re
from itertools import pairwise
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

MAX_COMMAND_CHARS = 20_000
# Git options before the subcommand that take the next word.
GIT_VALUE_FLAGS = {"-C", "-c", "--git-dir", "--work-tree"}
_UNREAD = "..."
_MAX_DEPTH = 3
_MAX_GROUPS = 8
_OPERATORS = ("&&", "||", ";;", "|&", ";", "|", "&", "\n")
_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,80}=")
_HEREDOC_OPEN = re.compile(
    r"<<-?[ \t]{0,8}(?:(['\"])([^'\"\n]{1,60})\1|\\?([A-Za-z_][\w.-]{0,60}))"
)
_REDIRECT = re.compile(r"(?:&|\d)?>{1,2}\|?(?:&\d|&-)?")
_DURATION = re.compile(r"\d{1,9}(?:\.\d{1,3})?[smhd]?")
_INTERPRETER = re.compile(r"(?:python|pypy)(?:\d(?:\.\d{1,2})?)?")
# Flags whose next word is program text, such as ``python -c`` and ``perl -ne``.
_CODE_FLAG = re.compile(r"-[A-Za-z]{0,8}[ceEp]|--eval|--print")
# Flags whose next word is a value: ``bash -euo pipefail``, ``python -W ignore``.
_TAKES_WORD = re.compile(r"-[a-z]{0,8}o|-[WX]")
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
# These flags of ``uv`` and ``npm`` say where the program runs.
_FOLDER_FLAGS = {"--directory", "--prefix"}
# These programs take such an option before the verb, as in ``npm --prefix web test``.
_ENTERS_FOLDER = {"bun", "make", "npm", "pnpm", "yarn"}
_ENTER_FLAG = re.compile(r"(-C|--(?:cwd|dir|directory|prefix))(?:=(.{1,400}))?")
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


class Segment:
    """One simple command between shell operators.

    ``targets`` are the files after ``>``, and ``sources`` the files after ``<``.
    ``appends`` says that a target keeps its older text. ``nested`` holds the commands of
    ``$(...)``, which run before this one. ``groups`` numbers the open ``(...)`` around it.
    """

    __slots__ = (
        "after",
        "appends",
        "before",
        "cwd",
        "groups",
        "heredoc",
        "nested",
        "sources",
        "targets",
        "words",
    )

    def __init__(self, before: str = "") -> None:
        self.words: list[str] = []
        self.targets: list[str] = []
        self.sources: list[str] = []
        self.nested: list[Segment] = []
        self.heredoc = ""
        self.appends = False
        self.before = before
        self.after = ""
        self.cwd = ""
        self.groups: tuple[int, ...] = ()

    @property
    def argv(self) -> list[str]:
        """The words from the real program on: wrappers and interpreters removed."""
        return _unwrap(self.words)

    @property
    def program(self) -> str:
        """The base name of the real program, or an empty string."""
        argv = self.argv
        return posixpath.basename(argv[0]) if argv else ""

    @property
    def script(self) -> str:
        """The program text in the command itself: after ``-c`` or in a here-document."""
        for flag, code in _leading_flags(self.argv):
            if _CODE_FLAG.fullmatch(flag) and not code.startswith("-"):
                return code or self.heredoc
        return self.heredoc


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
        self.groups: list[int] = []

    def run(self) -> list[Segment]:
        while self.pos < len(self.text):
            self._step(self.text[self.pos])
        self._end_segment("")
        return self.segments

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
        elif char in "()":
            self._group(char)
        elif char in " \t\r":
            self._end_word()
            self.pos += 1
        else:
            self._add(char)

    def _add(self, char: str) -> None:
        self.word.append(char)
        self.in_word = True
        self.pos += 1

    def _group(self, char: str) -> None:
        self._end_word()
        if char == "(":
            self.groups.append(self.pos)
        elif self.groups:
            self.groups.pop()
        if not self.current.words:
            self.current.groups = tuple(self.groups[:_MAX_GROUPS])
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
            nested = _Lexer(body, self.depth + 1).run()
            for item in nested:
                item.after = "|"  # Its output and its exit status go to the outer command.
            self.current.nested.extend(nested)

    def _comment(self) -> None:
        end = self.text.find("\n", self.pos)
        self.pos = len(self.text) if end < 0 else end

    def _input(self) -> None:
        self._end_word()
        match = _HEREDOC_OPEN.match(self.text, self.pos)
        if self.text.startswith("<<<", self.pos):
            self.pos += 3
        elif match is not None:
            self.heredocs.append((match.group(2) or match.group(3), self.current))
            self.pos = match.end()
        else:
            self.pos += 1
            if self.text[self.pos : self.pos + 1] != "(":
                self.sink = "sources"

    def _redirection(self) -> bool:
        starts = self.text.startswith((">", "&>"), self.pos)
        if self.in_word and not starts:
            return self._digit_in_word()
        match = _REDIRECT.match(self.text, self.pos)
        if match is None:
            return False
        self._end_word()
        self.pos = match.end()
        if not match.group().endswith(tuple("0123456789-")):
            self.sink = "targets"
            self.current.appends |= ">>" in match.group()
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
            self.current.groups = tuple(self.groups[:_MAX_GROUPS])


# Split ``command`` into segments and follow each ``cd`` from ``cwd``. The part after the limit
# becomes one unknown command.
def parse(command: str, cwd: str = "") -> list[Segment]:
    segments = _placed(_Lexer(command[:MAX_COMMAND_CHARS], 0).run(), cwd)
    if len(command) > MAX_COMMAND_CHARS:
        segments.append(Segment(before=";"))
        segments[-1].words = [_UNREAD]
    return [item for segment in segments for item in _inner_shell(segment) or [segment]]


# The segments in the order that they run, each with the folder that it runs in. A ``cd``
# inside ``$(...)`` or ``(...)`` does not move the commands outside.
def _placed(segments: list[Segment], cwd: str) -> list[Segment]:
    placed: list[Segment] = []
    entered: dict[int, str] = {}
    around: tuple[int, ...] = ()
    for segment in segments:
        left = [group for group in around if group not in segment.groups]
        cwd = entered[left[0]] if left else cwd
        around = segment.groups
        entered = {group: entered.get(group, cwd) for group in around}
        placed.extend(_placed(segment.nested, cwd))
        segment.cwd = cwd
        cwd = _next_folder(segment.argv, cwd)
        _enter_folder(segment)
        words = [part for word in segment.words for part in _split_folder(word)]
        for flag, folder in pairwise(words):
            if flag in _FOLDER_FLAGS:
                segment.cwd = resolve(folder, segment.cwd)
        placed.append(segment)
    return placed


# Take the folder option between the program and its verb out of the words, and go there.
def _enter_folder(segment: Segment) -> None:
    argv = segment.argv
    named = _ENTER_FLAG.fullmatch(argv[1]) if len(argv) > 1 else None
    if named is None or segment.program not in _ENTERS_FOLDER:
        return
    rest = argv[2:] if named.group(2) else argv[3:]
    folder = named.group(2) or "".join(argv[2:3])
    segment.words = [*segment.words[: 1 - len(argv)], *rest]
    segment.cwd = resolve(folder, segment.cwd)


# ``--directory=x`` as two words.
def _split_folder(word: str) -> list[str]:
    flag, _, folder = word.partition("=")
    return [flag, folder] if flag in _FOLDER_FLAGS and folder else [word]


# The folder after this command. ``cd``, ``cd -`` and ``popd`` lead to an unknown one.
def _next_folder(argv: list[str], cwd: str) -> str:
    if argv[:1] not in (["cd"], ["pushd"], ["popd"]):
        return cwd
    folders = [word for word in argv[1:] if word == "-" or not word.startswith("-")]
    return resolve(folders[0], cwd) if len(folders) == 1 and folders != ["-"] else ""


# Each flag before the first operand, with the word after it.
def _leading_flags(argv: list[str]) -> Iterator[tuple[str, str]]:
    pairs = pairwise(argv[1:])
    for flag, following in pairs:
        if not flag.startswith("-"):
            return
        yield flag, following
        if _TAKES_WORD.fullmatch(flag):
            next(pairs, None)


# The segments of ``bash -c "..."``, so a wrapped command stays readable.
def _inner_shell(segment: Segment) -> list[Segment]:
    if segment.program not in {"bash", "sh", "zsh"}:
        return []
    short = [pair for pair in _leading_flags(segment.argv) if not pair[0].startswith("--")]
    body = next((following for flag, following in short if flag.endswith("c")), "")
    stops = any("e" in flag for flag, _ in short)
    inner = _Lexer(f"set -e\n{body}" if body and stops else body, 1).run()
    for item in inner:
        item.targets.extend(segment.targets)
        item.appends |= segment.appends
    for first in inner[:1]:
        first.before = segment.before
    for last in inner[-1:]:
        last.after = last.after if last.after in {"|", "&"} else segment.after
    return _placed(inner, segment.cwd)


# Join ``path`` to ``cwd`` as text. An unknown expansion gives an empty path.
def resolve(path: str, cwd: str) -> str:
    home = _HOME.match(cwd)
    if home:
        path = _HOME_WORD.sub(home.group(), path, count=1)
    if "$" in path or path.startswith("~"):
        return ""
    if path.startswith("/"):
        return posixpath.normpath(path)
    return posixpath.normpath(posixpath.join(cwd, path)) if cwd else ""


# The folder that a git command works in, or an empty string when it is not known.
def git_folder(segment: Segment) -> str:
    folder, words = segment.cwd, iter(segment.argv[1:])
    for word in words:
        if not word.startswith("-"):
            break
        flag, _, value = word.partition("=")
        value = next(words, "") if word in GIT_VALUE_FLAGS else value
        if flag in {"-C", "--work-tree"}:
            folder = resolve(value, folder)
    return folder


# The files that ``rm``, ``trash`` or ``git rm`` names, made absolute when possible.
def removed_paths(segment: Segment, verb: str) -> list[str]:
    if segment.program in {"rm", "trash"}:
        return [resolve(word, segment.cwd) or word for word in segment.argv[1:]]
    if verb != "rm" or "--cached" in segment.argv:
        return []
    words = segment.argv[segment.argv.index(verb) + 1 :]
    return [resolve(word, git_folder(segment)) or word for word in words]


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


# The index after one wrapper, or ``None`` when no wrapper starts here.
def _after_wrapper(words: list[str], index: int) -> int | None:
    name = posixpath.basename(words[index])
    if words[index] in _KEYWORDS:
        return index + 1
    following = words[index + 1] if index + 1 < len(words) else ""
    if name in _RUNNERS and following == "run":
        return _skip_flags(words, index + 2)
    if _INTERPRETER.fullmatch(name):
        return _after_interpreter(words, index)
    if name not in _WRAPPERS or (name == "command" and following in {"-v", "-V"}):
        return None
    index = _skip_flags(words, index + 1)
    if name == "timeout" and index < len(words) and _DURATION.fullmatch(words[index]):
        return index + 1
    return index + 1 if name == "flock" else index


def _after_interpreter(words: list[str], index: int) -> int | None:
    position = index + 1
    while position < len(words) and words[position].startswith("-"):
        flag = words[position]
        if flag in {"-m", "-c", "-"}:
            module = flag == "-m" and position + 1 < len(words)
            return position + 1 if module else None
        position += 2 if flag in {"-W", "-X"} else 1
    return position if position < len(words) else None


def _skip_flags(words: list[str], index: int) -> int:
    while index < len(words) and words[index].startswith("-"):
        index += 2 if words[index] in _VALUE_FLAGS else 1
    return index
