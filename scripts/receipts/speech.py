"""What a shell command prints of the words that the agent wrote in it.

Such output is no evidence. ``spoken`` gives the lines that a command can repeat. ``None``
means that nobody can tell the command's own words from other output.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from .shell import Segment

_MAX_CHARS = 20_000
_MAX_PATTERNS = 100
_INTERPRETERS = ("python", "node", "ruby", "perl", "php", "bun", "deno", "bash", "sh", "zsh")
_PRINTS = re.compile(
    r"\bprint|\bstd(?:out|err)\b|\bconsole\.|\bputs\b|\becho\b|\bsay\b|\bos\.write\b|\blogging\b|/dev/"
)
_EXIT_STATUS = re.compile(
    r"\$\{?(?:\?|PIPESTATUS\[\d\]|pipestatus\[\d\]|(?:rc|ec|ret|status|code|exit)\b)\}?"
)
_VALUE = re.compile(r"[$`\\]")
_UNQUOTED_HEREDOC = re.compile(r"<<-?[ \t]{0,9}\w")
_FACT = re.compile(r"\d|://|pass|succe|merged|deploy|publish", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Speech:
    """The lines a command can repeat: whole lines, and patterns for lines with a value."""

    lines: frozenset[str] = frozenset()
    patterns: tuple[re.Pattern[str], ...] = ()
    states_a_fact: bool = False

    def holds(self, row: str) -> bool:
        """Whether ``row`` can be one of these lines."""
        text = row.strip()
        return text in self.lines or any(p.fullmatch(text) for p in self.patterns)


def _speech(text: str) -> Speech | None:
    """The printed lines of ``text``. ``None`` when a line can be anything.

    An exit status matches a short number. Any other value matches the rest of its line.
    """
    known = _EXIT_STATUS.sub("\0", text.replace("\\n", "\n"))
    whole: set[str] = set()
    patterns: list[re.Pattern[str]] = []
    fact = bool(_FACT.search(known))
    for line in filter(None, (line.strip() for line in known.split("\n"))):
        start, *value = _VALUE.split(line, maxsplit=1)
        if not start or len(patterns) == _MAX_PATTERNS:
            return None
        if value or "\0" in start:
            body = r"\d{1,3}".join(re.escape(part) for part in start.split("\0"))
            patterns.append(re.compile(body + (".*" if value else "")))
            fact = fact or bool(value)
        else:
            whole.add(line)
    return Speech(frozenset(whole), tuple(patterns), fact)


def _heredoc(text: str, command: str) -> Speech | None:
    if _UNQUOTED_HEREDOC.search(command):
        return _speech(text)
    lines = frozenset(line.strip() for line in text.split("\n")) - {""}
    return Speech(lines, (), bool(_FACT.search(text)))


def spoken(segment: Segment, command: str) -> Speech | None:
    """The lines of its own words that ``segment`` can print."""
    argv = segment.argv
    inline = argv[2] if len(argv) > 2 and argv[1] in {"-c", "-e", "-p"} else ""
    if segment.program.startswith(_INTERPRETERS) and (inline or segment.heredoc):
        return None if _PRINTS.search(inline or segment.heredoc) else Speech()
    if segment.program not in {"echo", "printf"} and not segment.heredoc:
        return Speech()
    if len(segment.heredoc) + sum(map(len, argv)) > _MAX_CHARS:
        return None
    if segment.heredoc:
        return _heredoc(segment.heredoc, command)
    if segment.program == "echo":
        flags = {word for word in argv[1:3] if word in {"-e", "-E", "-n", "-ne", "-en"}}
        return _speech(" ".join(argv[1 + len(flags) :])) if flags <= {"-e", "-E"} else None
    whole = len(argv) == 2 and argv[1].endswith("\\n") and "%" not in argv[1]
    return _speech(argv[1]) if whole else None


def together(found: Iterable[Speech | None]) -> Speech | None:
    """The lines that several commands can repeat."""
    lines: set[str] = set()
    patterns: list[re.Pattern[str]] = []
    fact = False
    for speech in found:
        if speech is None or len(patterns) + len(speech.patterns) > _MAX_PATTERNS:
            return None
        lines |= speech.lines
        patterns += speech.patterns
        fact = fact or speech.states_a_fact
    return Speech(frozenset(lines), tuple(patterns), fact)


_DEVICE = re.compile(r"/dev/(?:stdout|stderr|tty|null|fd/\d{1,3})|/proc/self/fd/\d{1,3}")


def to_a_file(segment: Segment) -> bool:
    """Whether the output of ``segment`` goes to a file and not to the reader."""
    return any(not _DEVICE.fullmatch(target) for target in segment.targets)
