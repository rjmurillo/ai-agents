#!/usr/bin/env python3
"""ADR-006 run-block scanner: an objective, re-runnable burn-down metric (#3084).

ADR-006 forbids business logic in workflow YAML ``run:`` blocks; the work is
tracked by #2967. That burn-down count ("93 genuine violations") came from a
one-off manual audit and could not be re-run or CI-tracked. This scanner makes
it reproducible: it flags ``run:`` block scalars over a code-line threshold that
also contain logic (conditionals, loops, parsing pipes, computed variables, or
output assembly), the same high-signal heuristic the manual audit used.

It is a METRIC by default (exit 0, prints the count + list). Pass ``--max N`` to
turn it into a ratchet gate that exits 1 when the violation count exceeds N, so
the burn-down cannot silently regress.

``--max`` alone leaves slack. The gate ran at ``--max 58`` while the real count
was 45, so 13 fresh violations could land green, and the comment promising to
lower the number after each extraction batch was the only thing enforcing it.
``--exact N`` closes that: the count must equal N, so an unrecorded improvement
fails just as loudly as a regression and the pinned number cannot go stale. This
matches ``ruff_count_ratchet.py`` and ``taste_count_ratchet.py``, which already
use equality for the same reason (#2967).

Exit codes (AGENTS.md): 0 ok, 1 over --max or off --exact, 2 config error.
"""

from __future__ import annotations

import argparse
import importlib
import json
import re
import sys
from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import ModuleType

_LEXER_FOLDER = (
    Path(__file__).resolve().parents[2] / "src" / "claude" / "skills" / "security-scan" / "scripts"
)


def _load_lexer(name: str) -> ModuleType:
    """Import a Bash lexer module of the ``security-scan`` skill, which is stdlib only."""
    folder = str(_LEXER_FOLDER)
    if folder not in sys.path:
        sys.path.append(folder)
    return importlib.import_module(name)


_lexer = _load_lexer("scan_bash_lexer")
_heredoc = _load_lexer("scan_bash_heredoc")

EXIT_OK = 0
EXIT_OVER_MAX = 1
EXIT_CONFIG = 2

_DEFAULT_THRESHOLD = 10
_SCAN_GLOBS = (
    ".github/workflows/*.yml",
    ".github/workflows/*.yaml",
    ".github/actions/*/action.yml",
)

# A run: key, optionally preceded by a YAML list dash, introducing a block
# scalar (| or >). Inline one-line commands (no block scalar) are single
# commands, not logic blocks, and are skipped.
_RUN_KEY = re.compile(r"^(?P<indent>\s*)(?:-\s+)?run:\s*(?P<scalar>[|>][+-]?\d*)\s*$")

# High-signal logic markers, matching the manual-audit criteria: conditionals,
# loops, parsing pipes, computed variables, and output assembly.
_LOGIC = re.compile(
    r"""(?xm)
    \bif\b | \belif\b | \bfor\b | \bwhile\b | \bcase\b |     # conditionals / loops
    ^\s*(?:export\s+)?[A-Za-z_][A-Za-z0-9_]*= |              # variable assignment
    \$\( |                                                    # command substitution
    \|\s*(?:jq|grep|sed|awk|python3?|cut|tr|head|tail|xargs)\b |  # parsing pipes
    >>?\s*"?\$?\{?\s*GITHUB_(?:OUTPUT|ENV|STEP_SUMMARY)       # output assembly
    """,
)

# A line whose command is a pure output builtin. Its quoted operands are
# message text, not shell source.
_STATIC_OUTPUT_CMD = re.compile(r"^\s*(?:echo|printf)\b")

# One quoted operand, honouring backslash escapes so an escaped quote does not
# end the match early.
_QUOTED_OPERAND = re.compile(r"""(?P<q>["'])(?P<text>(?:\\.|(?!(?P=q)).)*)(?P=q)""")

# Anything that makes a quoted operand evaluate rather than print: command
# substitution, parameter expansion, a bare variable, a special parameter
# (``$?``, ``$$``, ``$@``, ``$1``, and friends), or an unescaped backtick.
# Special parameters matter because blanking an operand that evaluates at
# runtime would undercount logic and make the metric less conservative.
_EXPANSION = re.compile(r"\$[({A-Za-z_?$@*#!0-9-]|(?<!\\)`")


def _blank_static_operands(line: str) -> str:
    """Blank every quoted operand on ``line`` that cannot evaluate."""

    def _blank(match: re.Match[str]) -> str:
        if _EXPANSION.search(match.group("text")):
            return match.group(0)
        return match.group("q") * 2

    return _QUOTED_OPERAND.sub(_blank, line)


def _strip_static_output(line: str) -> str:
    """Blank the message text of an ``echo``/``printf`` operand.

    ``_LOGIC`` matches shell keywords by word boundary, so English prose in a
    remediation message trips it: ``echo "Use forward slashes (/) for
    cross-platform compatibility"`` matches ``\\bfor\\b`` and the whole block is
    reported as business logic in YAML. Six live blocks were flagged this way
    on the words "for" and "if" alone, and the scanner's own contract
    (``test_large_pure_output_block_is_not_flagged``) says a pure output block
    is not a violation. The existing comment-stripping in ``scan_text`` is the
    same idea applied to ``#`` lines.

    Only operands that cannot evaluate are blanked. An operand carrying
    ``$(``, ``${``, ``$VAR``, or an unescaped backtick is left intact, so
    ``echo "$(gh pr list)"`` still reads as logic. Everything outside the
    quotes survives untouched, so a redirect to ``$GITHUB_STEP_SUMMARY``, a
    pipe into ``jq``, and a trailing ``if`` all still match.
    """
    if not _STATIC_OUTPUT_CMD.match(line):
        return line

    return _blank_static_operands(line)


# Bash honours single quotes in the pattern of ``"${v%'"'}"``. The lexer reads them as
# literal text there and would take the ``"`` between them for a closing quote.
# An escaped quote (``${v//\\'/}``) is already literal to both, so it is not an opener.
_PATTERN_EXPANSION = re.compile(r"""\$\{[\w@*]+[%#/](?:\\.|'[^']*'|[^'"}\\])*\}""")
_SINGLE_QUOTED = re.compile(r"'[^']*'")

# A heredoc operator, but not a ``<<<`` here-string.
_OPENER = re.compile(r"(?<!<)<<(?!<)")

# What can follow the delimiter word of a heredoc. Anything else is more of the word.
_WORD_ENDS = " \t;|&<>()`"

# Lexer modes that a heredoc body can start inside: ``(`` and ``case``. Any other mode
# (a quote, a substitution, arithmetic) must close before the shell reads the body.
_BODY_MODES = frozenset({_lexer._MODE_GROUP, _lexer._MODE_CASE})


class _Openers(deque[Any]):
    """Heredocs the lexer found, each paired with its nesting depth in ``stack``."""

    def __init__(self, stack: list[str]) -> None:
        super().__init__()
        self._stack = stack

    def append(self, heredoc: object) -> None:
        super().append((heredoc, len(self._stack)))


def _hide_pattern_quotes(line: str) -> str:
    """Replace the quoted text in ``${v%'"'}`` patterns, keeping the line length."""

    def _hide(match: re.Match[str]) -> str:
        return _SINGLE_QUOTED.sub(lambda quoted: "_" * len(quoted[0]), match[0])

    return _PATTERN_EXPANSION.sub(_hide, line)


def _continues(line: str, lexed: str) -> bool:
    """True when ``line`` ends in a live backslash, so the command goes on.

    The lexer drops a comment that runs to the line end, so a shorter ``lexed``
    means the backslash sits in one and joins nothing.
    """
    trailing = len(line) - len(line.rstrip("\\"))
    return trailing % 2 == 1 and len(lexed) == len(line)


def _has_unread_opener(line: str) -> bool:
    """True when the lexer cannot read the delimiter of an opener, as in ``<<$'EOF'``."""
    return any(
        _heredoc._HEREDOC_RE.match(line, opener.start()) is None
        for opener in _OPENER.finditer(line)
    )


def _has_unclear_delimiter(line: str) -> bool:
    """True when the lexer would look for the wrong terminator.

    It reads only the first piece of ``<<'END-'OF``, and it keeps the backslash that
    bash drops from ``<<"a\\$b"``.
    """
    return any(
        line[match.end() : match.end() + 1] not in _WORD_ENDS or "\\" in (match["double"] or "")
        for match in _heredoc._HEREDOC_RE.finditer(line)
    )


def _may_end_early(line: str, delimiter: str) -> bool:
    """True for a body line such as ``EOF)``, which ends a body inside ``$( )``.

    Bash runs what follows it, so a later exact ``EOF`` is not the end of this body.
    """
    text = line.lstrip("\t")
    return text.startswith(delimiter) and ")" in text


def _mask_quoted_heredocs(lines: Sequence[str]) -> list[str]:
    """Blank the body of every quoted heredoc, keeping its delimiters.

    A quoted delimiter disables all expansion, so the body is data the shell
    copies verbatim, not shell source. Counting it as code overstates the block
    and scanning it for keywords produces false positives: the remediation
    comment in ``investigation-claim-backstop.yml`` ends "See ADR-034 for
    details", and that ``for`` alone marked a static comment as shell logic.

    An unquoted delimiter still expands, so those bodies are left alone.

    The lexer decides what opens a heredoc. A ``<<'EOF'`` in a comment, in a
    quoted string, in an unquoted heredoc body, or in a ``<<<`` here-string opens
    nothing. Reading one as an opener blanked the live code after it and passed
    the block (issue #8547).

    Text stays visible when its end is in doubt: no terminator line follows, a body
    line may end it early, the delimiter is not a plain word, the opener sits in
    backticks, or a quote is still open at the block end.
    """
    masked = list(lines)
    margin = min((len(line) - len(line.lstrip(" ")) for line in lines if line.strip()), default=0)
    text = [_hide_pattern_quotes(line[margin:]) for line in lines]
    stack: list[str] = []
    pending = _Openers(stack)
    index = 0
    while index < len(text):
        line = text[index]
        lexed = _lexer._lex_line(line, stack, pending)
        index += 1
        # A quoted ``${`` still open here is most likely a quote the lexer misread.
        if _has_unread_opener(line) or _lexer._MODE_DQ_PARAM in stack:
            return masked
        if not pending:
            continue
        if _has_unclear_delimiter(line):
            return masked
        opened_inside = stack[pending[0][1] :]
        if _continues(line, lexed) or not _BODY_MODES.issuperset(opened_inside):
            continue
        # Any backtick in the body would end the substitution, and the body with it.
        if _lexer._MODE_TICK in stack:
            return masked
        while pending:
            heredoc, _depth = pending.popleft()
            end = index
            while end < len(text) and not _heredoc.is_terminator(text[end], heredoc):
                if _may_end_early(text[end], heredoc.delimiter):
                    return masked
                end += 1
            if end == len(text):
                return masked
            if heredoc.inert:
                masked[index:end] = [""] * (end - index)
            index = end + 1
    return list(lines) if stack else masked


def _strip_static_output_body(lines: Sequence[str]) -> list[str]:
    """Apply :func:`_strip_static_output` across a body, following continuations.

    A message list can span lines: ``printf '%s\\n' \\`` followed by bare
    quoted operands. Those continuation lines carry no command of their own, so
    a per-line check on the leading command never strips them and prose there
    still trips ``_LOGIC``. ``validate-adr-number-uniqueness.yml`` is flagged
    on exactly that shape.

    Continuation state is carried only from an ``echo``/``printf`` command, so
    an operand of any other command is left alone, and it ends at the first
    line without a trailing backslash.
    """
    stripped: list[str] = []
    continuing = False
    for line in lines:
        starts = bool(_STATIC_OUTPUT_CMD.match(line))
        stripped.append(_blank_static_operands(line) if starts or continuing else line)
        continuing = (starts or continuing) and line.rstrip().endswith("\\")
    return stripped


@dataclass(frozen=True, slots=True)
class RunBlock:
    """One ``run:`` block scalar found in a file."""

    line: int  # 1-based line of the run: key
    code_lines: int  # non-blank, non-comment body lines
    has_logic: bool
    body: str


def _body_lines(lines: Sequence[str], start: int, key_indent: int) -> tuple[list[str], int]:
    """Collect the block-scalar body after ``start`` (0-based key index).

    A body line belongs to the block when it is blank or indented deeper than the
    ``run:`` key. Returns (body_lines, next_index).
    """
    body: list[str] = []
    j = start + 1
    while j < len(lines):
        raw = lines[j]
        if raw.strip() == "":
            body.append(raw)
            j += 1
            continue
        indent = len(raw) - len(raw.lstrip())
        if indent > key_indent:
            body.append(raw)
            j += 1
        else:
            break
    return body, j


def _count_code_lines(body: Iterable[str]) -> int:
    """Non-blank body lines that are not pure comments."""
    count = 0
    for raw in body:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        count += 1
    return count


def scan_text(text: str) -> list[RunBlock]:
    """Return every ``run:`` block scalar in ``text`` with its metrics."""
    lines = text.splitlines()
    blocks: list[RunBlock] = []
    i = 0
    while i < len(lines):
        match = _RUN_KEY.match(lines[i])
        if match is None:
            i += 1
            continue
        key_indent = len(match.group("indent"))
        body, nxt = _body_lines(lines, i, key_indent)
        body_text = "\n".join(body)
        # Filter out comments and blank lines before logic detection to avoid
        # false positives from keywords appearing only in comment text, blank
        # the message text of pure output commands for the same reason (prose
        # in a remediation `echo` is not shell logic), and blank quoted heredoc
        # bodies, which are inert text rather than shell source.
        code_body = _mask_quoted_heredocs(body)
        code_only_text = "\n".join(
            _strip_static_output_body(
                [line for line in code_body if line.strip() and not line.strip().startswith("#")]
            )
        )
        blocks.append(
            RunBlock(
                line=i + 1,
                code_lines=_count_code_lines(code_body),
                has_logic=bool(_LOGIC.search(code_only_text)),
                body=body_text,
            )
        )
        i = nxt
    return blocks


def is_violation(block: RunBlock, threshold: int) -> bool:
    """A block violates ADR-006 when it is large AND carries logic."""
    return block.code_lines > threshold and block.has_logic


def _iter_targets(root: Path) -> list[Path]:
    targets: list[Path] = []
    for pattern in _SCAN_GLOBS:
        targets.extend(sorted(root.glob(pattern)))
    return targets


def scan_repo(root: Path, threshold: int) -> list[dict[str, object]]:
    """Scan the repo's workflow/action files, returning violation records."""
    found: list[tuple[str, RunBlock]] = []
    for path in _iter_targets(root):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        rel = path.relative_to(root).as_posix()
        for block in scan_text(text):
            if is_violation(block, threshold):
                found.append((rel, block))
    found.sort(key=lambda rb: (-rb[1].code_lines, rb[0], rb[1].line))
    return [
        {"file": rel, "line": block.line, "code_lines": block.code_lines} for rel, block in found
    ]


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ADR-006 run-block burn-down scanner (#3084).")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Repo root.")
    parser.add_argument(
        "--threshold",
        type=int,
        default=_DEFAULT_THRESHOLD,
        help=f"Min body code lines to count as a violation (default {_DEFAULT_THRESHOLD}).",
    )
    parser.add_argument(
        "--max",
        type=int,
        default=None,
        dest="max_allowed",
        help="Slack gate: exit 1 when the violation count exceeds MAX.",
    )
    parser.add_argument(
        "--exact",
        type=int,
        default=None,
        help="Ratchet gate: exit 1 unless the violation count equals EXACT.",
    )
    parser.add_argument("--format", choices=("json", "human"), default="human")
    return parser.parse_args(argv)


def _exact_mismatch_message(count: int, expected: int, root: Path) -> str:
    """Explain an ``--exact`` miss in the direction it actually failed."""
    command = f"python3 scripts/ci/adr006_run_block_scanner.py --root {root}"
    if count > expected:
        return (
            f"ADR-006 scanner: {count} violations exceeds --exact {expected} "
            f"(+{count - expected}). Extract the new run: block into a tested "
            f"module, or fix the logic that made an existing block grow."
        )
    return (
        f"ADR-006 scanner: {count} violations is below --exact {expected} "
        f"(-{expected - count}). Lower the number in "
        f".github/workflows/pr-validation.yml so the improvement is recorded "
        f"and cannot be spent later. Current count: {command}"
    )


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    root = args.root.resolve()
    if not root.is_dir():
        print(f"error: root not found: {root}", file=sys.stderr)
        return EXIT_CONFIG
    if args.threshold < 0:
        print("error: --threshold must be >= 0", file=sys.stderr)
        return EXIT_CONFIG
    if args.max_allowed is not None and args.exact is not None:
        print("error: --max and --exact are mutually exclusive", file=sys.stderr)
        return EXIT_CONFIG

    violations = scan_repo(root, args.threshold)
    count = len(violations)

    if args.format == "json":
        payload = {"threshold": args.threshold, "count": count, "violations": violations}
        print(json.dumps(payload, indent=2))
    else:
        print(f"ADR-006 run-block violations (> {args.threshold} code lines + logic): {count}")
        for v in violations:
            print(f"  {v['file']}:{v['line']}  ({v['code_lines']} code lines)")

    if args.max_allowed is not None and count > args.max_allowed:
        print(
            f"ADR-006 scanner: {count} violations exceeds --max {args.max_allowed}.",
            file=sys.stderr,
        )
        return EXIT_OVER_MAX
    if args.exact is not None and count != args.exact:
        print(_exact_mismatch_message(count, args.exact, root), file=sys.stderr)
        return EXIT_OVER_MAX
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
