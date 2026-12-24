#!/usr/bin/env python3
"""Find the proof a repository's contributor docs ask for in a PR description.

A PR template and a CI gate are easy to see. A sentence in ``CONTRIBUTING.md``
that says "include the dry-run output in the PR description" is not, and no
check fails when it is missed: a reviewer asks for it after the PR opens.

The docs are read from the base ref, never the working tree, so a PR cannot
edit the rules that it is held to (#6506). Read ``path:line`` for the full rule.

Stdlib only. ``prepare_pr_body.py`` loads this file by path and seeds a
``## Required evidence`` section from it. The command line below loads that
script the same way for its git helper and base ref checks.

Exit codes (ADR-035): 0 done, with or without rules; 2 the base ref is missing
or invalid; 3 git failed.
"""

from __future__ import annotations

import argparse
import json
import re
import runpy
import sys
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    import subprocess
    from collections.abc import Callable, Iterator

    Git = Callable[..., subprocess.CompletedProcess[bytes]]

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3

MAX_RULES = 12
MAX_RULE_CHARS = 300
MAX_LIST_ITEMS = 8
MAX_DOC_BYTES = 256 * 1024
_REGULAR_BLOB_MODES = frozenset({"100644", "100755"})
_LS_TREE_FIELDS = 4

_DOC_RE = re.compile(
    r"(?:(?:\.github/|docs/)?CONTRIBUTING(?:\.\w+)?|AGENTS\.md|CLAUDE\.md"
    r"|\.github/copilot-instructions\.md|\.github/instructions/.+\.instructions\.md)",
    re.IGNORECASE,
)
_SCOPED_DOC_PREFIX = ".github/instructions/"

# A rule names a pull request, a kind of proof, and an obligation in one sentence.
_PR_RE = re.compile(r"\b(?:PRs?|pull requests?)\b(?! ?#\d)", re.IGNORECASE)
_PROOF_RE = re.compile(
    r"\b(?:evidence|outputs?|logs?|screenshots?|recordings?|proof|dry[- ]run"
    r"|(?:test|benchmark) results?|coverage (?:reports?|summary|results?)"
    r"|before[- ]and[- ]after)\b",
    re.IGNORECASE,
)
_ASK_RE = re.compile(
    r"\b(?:must|shall|requires?|required|requirement|includes?|attach|paste|provide|add|post)\b",
    re.IGNORECASE,
)
_WAIVED_RE = re.compile(r"\b(?:no need|not required|optional(?:ly)?)\b", re.IGNORECASE)
_CLAUSE_RE = re.compile(r"[,;]|\bbut\b", re.IGNORECASE)
_MUST_RE = re.compile(r"\bmust\b", re.IGNORECASE)
# A ban runs to the end of its clause: "must include test results; never paste secrets".
_BAN_RE = re.compile(
    r"\b(?:(?:must|shall|should|may|can|do) ?not|don't|never)\b"
    r".*?(?=;|\b(?:and|but) (?:must|include|attach|paste|provide|add|post)\b|$)",
    re.IGNORECASE,
)
# "Attach a log section titled `## Validation Log`" names no PR, but only a PR body has headings.
_TITLED_RE = re.compile(
    r"\b(?:attach|paste|add|include|provide)\b[^.]{0,200}\b(?:section|heading|titled|under)\b"
    r"[^.`]{0,200}`#{1,4} [^`]+`",
    re.IGNORECASE,
)
_ELSEWHERE_RE = re.compile(
    r"\b(?:to|in|into|of) (?:the |your |each |every )?(?:\S+ )?"
    r"(?:README|CHANGELOG|docs?|documentation|files?|pages?|issues?|ADRs?)\b",
    re.IGNORECASE,
)
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z*`])")

_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
# A fence may open right after a list marker, but it closes on a line of its own.
_FENCE_RE = re.compile(r"\s*(?:(?:[-*+]|\d+[.)])\s+)*(```+(?=[^`]*$)|~~~+)")
_ITEM_RE = re.compile(r"(\s*)(?:[-*+]|\d+[.)])\s+(.*)")
# A code span: a run of backticks, text that neither starts nor ends with one, the same run.
_CODE_RE = re.compile(r"(?<![\\`])((`+)(?:[^`]|[^`].*?[^`])\2)(?=[^`]|$)")
# The length limits keep a match attempt short on a line full of brackets.
_LINK_RE = re.compile(r"!?\[([^\]]{0,300})\]\([^)\s]{0,500}(?:\s+\"[^\"]{0,300}\")?\)")
_CODE_OR_LINK_RE = re.compile(f"{_CODE_RE.pattern}|{_LINK_RE.pattern}")
_URL_RE = re.compile(r"<?https?://[^\s>)]+>?")
_SCOPE_RE = re.compile(
    r"""^applyTo:[ \t]*(?:"([^"\n]+)"|'([^'\n]+)'|([^\s#>|\[][^\n]*?))[ \t]*(?:[ \t]#[^\n]*)?\r?$""",
    re.MULTILINE,
)
_DASH_RE = re.compile(f"\\s*[{chr(0x2013)}{chr(0x2014)}]\\s*")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")

SECTION_HEADING = "## Required evidence"
_SECTION_NOTE = (
    "<!-- This repository's contributor docs ask for proof in the PR description.\n"
    "Read each cited line on the base branch. Under each item, paste the real output, or say\n"
    "why the rule does not cover this change. Mark a check you did not run as NOT RUN. -->"
)


class EvidenceRulesError(RuntimeError):
    """Git could not read the contributor docs."""

    def __init__(self, purpose: str, detail: str) -> None:
        super().__init__(f"cannot {purpose}: {detail}")


class Block(NamedTuple):
    """One paragraph, heading, table row, or list item with its wrapped lines joined."""

    line: int
    indent: int
    is_item: bool
    text: str


class Rule(NamedTuple):
    """One rule and every ``path:line`` that states it."""

    text: str
    places: tuple[str, ...]


class Report(NamedTuple):
    """The rules found, and whether path-scoped instruction files could be matched."""

    rules: tuple[Rule, ...]
    scoped: bool


# Fenced code and HTML comments are not rules, so they yield no block.
def _blocks(text: str) -> list[Block]:
    text = _COMMENT_RE.sub(lambda match: "\n" * match.group().count("\n"), text)
    blocks: list[Block] = []
    fence = ""
    open_block = False
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if fence:
            closes = line.startswith(fence) and not line.strip(fence[0])
            fence = "" if closes else fence
            continue
        marker = _FENCE_RE.match(raw)
        if marker or not line:
            fence = marker.group(1) if marker else ""
            open_block = False
            continue
        item = _ITEM_RE.match(raw)
        if open_block and not item and not line.startswith(("#", "|", ">")):
            blocks[-1] = blocks[-1]._replace(text=f"{blocks[-1].text} {line}")
            continue
        body = item.group(2).strip() if item else line
        blocks.append(Block(number, len(item.group(1)) if item else 0, item is not None, body))
        open_block = not line.startswith(("#", "|"))
    return blocks


def _is_waived(clause: str) -> bool:
    return bool(_WAIVED_RE.search(clause)) and not _MUST_RE.search(clause)


def _is_rule(sentence: str) -> bool:
    clauses = _CLAUSE_RE.split(_BAN_RE.sub("", sentence))
    asked = " ".join(clause for clause in clauses if not _is_waived(clause))
    names_pr = _PR_RE.search(asked) or (
        _TITLED_RE.search(asked) and not _ELSEWHERE_RE.search(asked)
    )
    return bool(names_pr and _PROOF_RE.search(asked) and _ASK_RE.search(asked))


def _asks_for_proof(text: str) -> bool:
    return any(_is_rule(sentence) for sentence in _SENTENCE_RE.split(text))


# The list a rule ending in a colon introduces, up to MAX_LIST_ITEMS items.
def _list_after(blocks: list[Block], index: int) -> list[str]:
    rule = blocks[index]
    items: list[Block] = []
    for block in blocks[index + 1 :]:
        first = items[0].indent if items else block.indent
        # A nested list ends at the parent's indent; a flat one shares the rule's indent only
        # when the rule is a wrapped list item whose items are code spans.
        nested = block.indent > rule.indent or not rule.is_item or block.text.startswith("`")
        if not block.is_item or not nested or block.indent < first:
            break
        if block.indent == first:
            items.append(block)
    shown = [block.text for block in items[:MAX_LIST_ITEMS]]
    return [*shown, f"and {len(items) - len(shown)} more"] if len(items) > len(shown) else shown


def _safe_prose(text: str) -> str:
    text = _URL_RE.sub("(link)", re.sub(r"\s+", " ", text))
    text = re.sub(r"#(?=\d)|\bGH-(?=\d)", "no. ", text)
    text = re.sub(r"@(?=[\w-])", "", text)
    return text.replace("**", "").replace("__", "").replace(" | ", ": ")


# Half a code span would turn its text back into prose, so the cut drops the whole span.
def _cut(pieces: list[str]) -> str:
    room = MAX_RULE_CHARS - 3
    kept = ""
    for index, piece in enumerate(pieces):
        if len(kept) + len(piece) > room:
            kept += "" if index % 2 else piece[: room - len(kept)]
            break
        kept += piece
    return f"{kept.rstrip()}..."


def safe_text(text: str) -> str:
    """Make rule text safe to paste into a PR body.

    A mention would notify someone, ``Fixes #1`` would close an issue, a link
    would create a cross-reference, an unclosed comment would hide the rest of the
    body, and an em or en dash fails the ship body check. GitHub acts on none of
    the first three inside a code span, so a command there keeps its text. Only
    control characters, comment markers, and those dashes are replaced everywhere.

    Returns:
        One line of at most ``MAX_RULE_CHARS`` characters.
    """
    text = _CODE_OR_LINK_RE.sub(lambda match: match.group(1) or match.group(3), text)
    text = _CONTROL_RE.sub(" ", text)
    text = re.sub(r"<!--|-->", "", _DASH_RE.sub(", ", text))
    text = re.sub(r"^\s*\[[ xX]\]\s*", "", text)
    # The pattern has two groups, so a split yields prose, span, run, prose, ...
    pieces = _CODE_RE.split(text.strip("| "))
    pieces[::3] = map(_safe_prose, pieces[::3])
    del pieces[2::3]
    whole = "".join(pieces)
    return whole if len(whole) <= MAX_RULE_CHARS else _cut(pieces)


def rules_in(text: str) -> list[tuple[int, str]]:
    """Find the blocks that ask for proof in a PR description.

    Returns:
        ``(line, rule)`` for each one, in file order.
    """
    blocks = _blocks(text)
    found: list[tuple[int, str]] = []
    for index, block in enumerate(blocks):
        if block.text.startswith("#") or not _asks_for_proof(block.text):
            continue
        items = _list_after(blocks, index) if block.text.rstrip("*_ ").endswith(":") else []
        found.append((block.line, safe_text(" ".join([block.text, "; ".join(items)]))))
    return found


# A comma inside {a,b} does not separate globs.
def _split_globs(value: str) -> list[str]:
    return [part.strip() for part in re.split(r",(?![^{}]*\})", value) if part.strip()]


def _token_regex(token: str) -> str:
    fixed = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    if token.startswith("{") and token.endswith("}"):
        return "(?:" + "|".join(re.escape(part) for part in token[1:-1].split(",")) + ")"
    return fixed.get(token, re.escape(token))


def _glob_regex(glob: str) -> re.Pattern[str]:
    tokens = re.split(r"(\*\*/|\*\*|\*|\?|\{[^{}]*\})", glob)
    return re.compile("".join(map(_token_regex, tokens)))


def _covers(glob: str, changed: list[str]) -> bool:
    pattern = _glob_regex(glob)
    names = changed if "/" in glob else [path.rsplit("/", 1)[-1] for path in changed]
    return any(map(pattern.fullmatch, names))


def applies_to(text: str, changed: list[str]) -> bool:
    """Match a path-scoped instruction file against the changed paths.

    A file with no ``applyTo``, or with one written as a YAML list or block that
    this does not read, covers every change: an extra rule costs one line, and a
    dropped one costs a review round.

    Returns:
        Whether the file covers at least one changed path.
    """
    front = re.match(r"\ufeff?---\r?\n(.*?)\r?\n---", text, re.DOTALL)
    scope = _SCOPE_RE.search(front.group(1) if front else "")
    globs = _split_globs(next(filter(None, scope.groups()))) if scope else ["**"]
    return any(_covers(glob.strip("'\""), changed) for glob in globs)


def _read(git: Git, purpose: str, *args: str) -> bytes:
    result = git(*args)
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise EvidenceRulesError(purpose, detail)
    return result.stdout


# (path, sha) for each contributor doc that is a regular file at base_ref.
def _docs(git: Git, base_ref: str) -> list[tuple[str, str]]:
    entries: list[bytes] = []
    for args in ((base_ref,), ("-r", base_ref, "--", ".github", "docs")):
        listing = _read(git, f"list {base_ref!r}", "ls-tree", "--full-tree", "--long", "-z", *args)
        entries += listing.split(b"\0")
    docs = []
    for entry in entries:
        meta, _, name = entry.decode("utf-8", "replace").partition("\t")
        fields = meta.split()
        if len(fields) != _LS_TREE_FIELDS or not _DOC_RE.fullmatch(name):
            continue
        mode, _kind, sha, size = fields
        if mode in _REGULAR_BLOB_MODES and size.isdigit() and int(size) <= MAX_DOC_BYTES:
            docs.append((name, sha))
    return docs


# None when git cannot compare the branch to the base.
def _changed_paths(git: Git, base_ref: str) -> list[str] | None:
    diff = git("diff", "--name-only", "--no-renames", "-z", f"{base_ref}...HEAD")
    if diff.returncode != 0:
        return None
    return [path for path in diff.stdout.decode("utf-8", "replace").split("\0") if path]


# (rule, path:line) for each rule in a doc that covers the change, in reading order.
def _found(git: Git, base_ref: str, changed: list[str] | None) -> Iterator[tuple[str, str]]:
    for path, sha in _docs(git, base_ref):
        blob = _read(git, f"read {path} at {base_ref!r}", "cat-file", "blob", sha)
        text = blob.decode("utf-8", "replace")
        if path.startswith(_SCOPED_DOC_PREFIX) and (
            changed is None or not applies_to(text, changed)
        ):
            continue
        yield from ((rule, f"{path}:{line}") for line, rule in rules_in(text))


def find_rules(git: Git, base_ref: str) -> Report:
    """Read the proof that the contributor docs at ``base_ref`` ask for.

    ``git`` runs one git command in the checkout. A path-scoped instruction file
    counts only when it covers a changed path. When git cannot name the changed
    paths, those files are skipped and ``Report.scoped`` is False.

    Returns:
        Each distinct rule once, with every place that states it.
    """
    changed = _changed_paths(git, base_ref)
    found = list(_found(git, base_ref, changed))
    rules = tuple(
        Rule(text, tuple(place for other, place in found if other == text))
        for text in dict.fromkeys(rule for rule, _place in found)
    )
    return Report(rules, changed is not None)


def render_section(report: Report) -> str:
    """Write the ``## Required evidence`` section for a PR body.

    Returns:
        The section, or "" when the report holds no rule.
    """
    if not report.rules:
        return ""
    lines = [SECTION_HEADING, "", _SECTION_NOTE, ""]
    for rule in report.rules[:MAX_RULES]:
        where = ", ".join(f"`{place}`" for place in rule.places)
        lines.append(f"- [ ] {rule.text} ({where})")
    hidden = len(report.rules) - MAX_RULES
    if hidden > 0:
        lines.append(f"- [ ] {hidden} more rules: run `pr_evidence_rules.py` for the full list")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="List the proof this repository's contributor docs ask for in a PR description."
    )
    parser.add_argument("--base", help="base ref to read the docs from (default: origin's default)")
    parser.add_argument("--repo-root", type=Path, default=Path(), help="checkout to read")
    parser.add_argument(
        "--output-format",
        choices=["json", "human", "auto"],
        default="auto",
        help="'json' prints one JSON object; 'human' and 'auto' print text lines (default: auto)",
    )
    parser.add_argument(
        "--json",
        dest="output_format",
        action="store_const",
        const="json",
        default="auto",
        help="same as --output-format json",
    )
    args = parser.parse_args(argv)
    prepare = runpy.run_path(str(Path(__file__).with_name("prepare_pr_body.py")))
    failure = EXIT_EXTERNAL
    try:
        base = prepare["_default_base_ref"](args.repo_root)
        if args.base is not None:
            base = args.base
        failure = EXIT_CONFIG
        prepare["_require_base_ref"](args.repo_root, base)
    except prepare["PreparePrBodyError"] as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return failure
    try:
        report = find_rules(partial(prepare["_git"], args.repo_root), base)
    except (EvidenceRulesError, prepare["PreparePrBodyError"]) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_EXTERNAL
    if args.output_format == "json":
        rules = [{"text": rule.text, "places": list(rule.places)} for rule in report.rules]
        print(json.dumps({"base": base, "scoped_docs_read": report.scoped, "rules": rules}))
        return EXIT_OK
    for rule in report.rules:
        print(f"EVIDENCE_RULE: {', '.join(rule.places)}: {rule.text}")
    print(f"RULES: {len(report.rules)} at {base}")
    if not report.scoped:
        print("WARNING: no merge base with HEAD, so .github/instructions/ files were not read")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
