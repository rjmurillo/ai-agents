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
import json
import re
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import takewhile
from pathlib import Path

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
_RUN_KEY = re.compile(r"^(?P<indent>\s*(?:-\s+)?)run:\s*(?P<scalar>[|>][+-]?\d*)\s*$")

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


# The shell that the scanner can read without doubt: words, strings, comments, plain
# expansions, and redirections. A heredoc body is hidden only after nothing but this, because
# a quote or a ``<<`` that the scanner misplaces hides live code (issue #8547). Add no
# bracket, parenthesis, or backtick: each one can turn a later ``<<`` or ``#`` into text.
# ``_READING_CHANGE`` names the plain words that change how bash reads the lines after them.
_PLAIN_EXPANSION = r"\$(?: \w | \{\w+ (?: :[\w./:-]* )? \} )"
_PLAIN_SHELL = re.compile(
    rf"""
    (?P<newline>\n)
  | <<(?P<dash>-?)[ \t]*(?P<quote>['"])(?P<delimiter>[\w.-]+)(?P=quote)(?=[ \t\n;|&<>]|\Z)
  | (?P<comment> (?<![^ \t\n;]) \#[^\n]* )
  | (?: [\w./:,+%=@-] | [ \t;|&>] | <(?!<)
      | (?<![^ \t\n]) \\\n
      | '[^'\n]*'
      | "(?: [^"\\$`\n] | \\[^\n] | {_PLAIN_EXPANSION} )*+"
      | {_PLAIN_EXPANSION}
    )+
    """,
    re.VERBOSE | re.ASCII,
)
# An alias can stand for ``#``, and history expansion can add a quote. Both need one of these.
_READING_CHANGE = re.compile(
    r"\b(?:alias|expand_aliases|posix|history|histexpand)\b | \bset\b [^\n]* [ \t]-\w*H",
    re.VERBOSE | re.ASCII,
)
# Python splits lines at these characters. YAML and bash do not agree on them.
_UNUSUAL_LINE_BREAK = re.compile(r"\r(?!\n)|[\v\f\x1c-\x1e\x85\u2028\u2029]")


def _quoted_heredoc_rows(lines: Sequence[str]) -> set[int]:
    """Find the lines that bash is certain to read as the body of a quoted heredoc.

    Returns:
        Their indexes, up to the first text outside ``_PLAIN_SHELL`` or in ``_READING_CHANGE``.
    """
    text = "\n".join(lines)
    rows: set[int] = set()
    pending: list[re.Match[str]] = []
    position = row = 0
    while token := _PLAIN_SHELL.match(text, position):
        if not token["comment"] and _READING_CHANGE.search(token[0]):
            return rows
        position = token.end()
        row += token[0].count("\n")
        if token["delimiter"]:
            pending.append(token)
        if not token["newline"]:
            continue
        for opener in pending:
            ends = (
                index
                for index in range(row, len(lines))
                if opener["delimiter"]
                == (lines[index].lstrip("\t") if opener["dash"] else lines[index])
            )
            end = next(ends, None)
            if end is None:
                return rows
            rows.update(range(row, end))
            position += sum(len(line) + 1 for line in lines[row : end + 1])
            row = end + 1
        pending = []
    return rows


def _mask_quoted_heredocs(lines: Sequence[str]) -> list[str]:
    """Blank the body of every quoted heredoc, keeping its delimiters.

    A quoted delimiter disables all expansion, so the body is data the shell
    copies verbatim, not shell source. Counting it as code overstates the block
    and scanning it for keywords produces false positives: the remediation
    comment in ``investigation-claim-backstop.yml`` ends "See ADR-034 for
    details", and that ``for`` alone marked a static comment as shell logic.

    An unquoted delimiter still expands, so those bodies are left alone. So is
    a body with no terminator, and every body after shell that is not plain.
    """
    # YAML takes the margin from the first line with text, and the first line to the left
    # of it ends the script. What follows is a YAML comment, not shell.
    first = next((line for line in lines if line.strip(" ")), "")
    margin = len(first) - len(first.lstrip(" "))
    script = takewhile(lambda line: not line.strip() or not line[:margin].strip(" "), lines)
    hidden = _quoted_heredoc_rows([line[margin:] for line in script])
    return ["" if index in hidden else line for index, line in enumerate(lines)]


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
    lines_are_certain = not _UNUSUAL_LINE_BREAK.search(text)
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
        # YAML joins the lines of a ``>`` block, so its heredocs are not the ones seen here.
        # A digit (``|2``) sets the margin by hand, so the first line does not show it.
        scalar = match.group("scalar")
        maskable = lines_are_certain and scalar.startswith("|") and not re.search(r"\d", scalar)
        code_body = _mask_quoted_heredocs(body) if maskable else body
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
