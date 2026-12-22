#!/usr/bin/env python3
"""Find the proof a repository's contributor docs ask for in a PR description.

A PR template and a CI gate are easy to see. A sentence in ``CONTRIBUTING.md``
that says "include the dry-run output in the PR description" is not, and no
check fails when it is missed: a reviewer asks for it after the PR opens.

The docs are read from the base ref, never the working tree, so a PR cannot
edit the rules that it is held to (#6506). Read ``path:line`` for the full rule.

Stdlib only. ``prepare_pr_body.py`` loads this file by path and seeds a
``## Required evidence`` section from it.

Exit codes (ADR-035): 0 done, with or without rules; 2 the base ref is missing
or invalid; 3 git failed.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3

MAX_RULES = 12
MAX_RULE_CHARS = 300
MAX_LIST_ITEMS = 8
_MAX_DOC_BYTES = 256 * 1024
_GIT_TIMEOUT_SECONDS = 30
_FALLBACK_BASE_REF = "origin/main"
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
_WAIVED_RE = re.compile(
    r"\b(?:do not|don't|never|no need|not required|optional(?:ly)?)\b", re.IGNORECASE
)
# "Attach a log section titled `## Validation Log`" names no PR, but only a PR body has headings.
_TITLED_RE = re.compile(
    r"\b(?:attach|paste|add|include|provide)\b[^.]*\b(?:section|heading|titled|under)\b"
    r"[^.`]*`#{1,4} [^`]+`",
    re.IGNORECASE,
)
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z*`])")

_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_FENCE_RE = re.compile(r"\s*(```+|~~~+)")
_ITEM_RE = re.compile(r"(\s*)(?:[-*+]|\d+[.)])\s+(.*)")
_LINK_RE = re.compile(r"!?\[([^\]]*)\]\([^)\s]*(?:\s+\"[^\"]*\")?\)")
_URL_RE = re.compile(r"<?https?://[^\s>)]+>?")
_DASH_RE = re.compile(f"\\s*[{chr(0x2013)}{chr(0x2014)}]\\s*")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")

SECTION_HEADING = "## Required evidence"
_SECTION_NOTE = (
    "<!-- This repository's contributor docs ask for proof in the PR description.\n"
    "Read each cited line on the base branch. Under each item, paste the real output, or say\n"
    "why the rule does not cover this change. Mark a check you did not run as NOT RUN. -->"
)


class EvidenceRulesError(RuntimeError):
    """The base ref is unusable, or git failed."""

    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.code = code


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


def _blocks(text: str) -> list[Block]:
    """Split Markdown into blocks; drop fenced code and HTML comments."""
    text = _COMMENT_RE.sub(lambda match: "\n" * match.group().count("\n"), text)
    blocks: list[Block] = []
    fence = ""
    open_block = False
    for number, raw in enumerate(text.splitlines(), 1):
        marker = _FENCE_RE.match(raw)
        if marker and (not fence or marker.group(1).startswith(fence)):
            fence = "" if fence else marker.group(1)
            open_block = False
            continue
        line = raw.strip()
        if fence or not line:
            open_block = open_block and bool(fence)
            continue
        item = _ITEM_RE.match(raw)
        if open_block and not item and not line.startswith(("#", "|", ">")):
            blocks[-1] = blocks[-1]._replace(text=f"{blocks[-1].text} {line}")
            continue
        body = item.group(2).strip() if item else line
        blocks.append(Block(number, len(item.group(1)) if item else 0, item is not None, body))
        open_block = not line.startswith(("#", "|"))
    return blocks


def _asks_for_proof(text: str) -> bool:
    for sentence in _SENTENCE_RE.split(text):
        if _WAIVED_RE.search(sentence) and not re.search(r"\bmust\b", sentence, re.IGNORECASE):
            continue
        if _TITLED_RE.search(sentence):
            return True
        if all(rx.search(sentence) for rx in (_PR_RE, _PROOF_RE, _ASK_RE)):
            return True
    return False


def _list_after(blocks: list[Block], index: int) -> list[str]:
    """The list a rule ending in a colon introduces, at most ``MAX_LIST_ITEMS`` items."""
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


def safe_text(text: str) -> str:
    """One line that can sit in a PR body without side effects.

    A mention would notify someone, ``Fixes #1`` would close an issue, a link
    would create a cross-reference, an unclosed comment would hide the rest of the
    body, and an em or en dash fails the ship body check.
    """
    text = _CONTROL_RE.sub(" ", _LINK_RE.sub(r"\1", text))
    text = _URL_RE.sub("(link)", text)
    text = _DASH_RE.sub(", ", text)
    text = re.sub(r"<!--|-->", "", text)
    text = re.sub(r"#(?=\d)|\bGH-(?=\d)", "no. ", text)
    text = re.sub(r"@(?=[\w-])", "", text)
    text = re.sub(r"^\[[ xX]\]\s*", "", text.replace("**", "").replace("__", ""))
    text = " ".join(text.strip("| ").replace(" | ", ": ").split())
    if len(text) <= MAX_RULE_CHARS:
        return text
    text = text[: MAX_RULE_CHARS - 3].rstrip()
    # An odd backtick would turn the rest of the list into a code span.
    return text + ("`..." if text.count("`") % 2 else "...")


def rules_in(text: str) -> list[tuple[int, str]]:
    """``(line, rule)`` for each block that asks for proof in a PR description."""
    blocks = _blocks(text)
    found: list[tuple[int, str]] = []
    for index, block in enumerate(blocks):
        if block.text.startswith("#") or not _asks_for_proof(block.text):
            continue
        items = _list_after(blocks, index) if block.text.rstrip("*_ ").endswith(":") else []
        found.append((block.line, safe_text(" ".join([block.text, "; ".join(items)]))))
    return found


def _split_globs(value: str) -> list[str]:
    """Split a comma list, but not inside ``{a,b}``."""
    return [part.strip() for part in re.split(r",(?![^{}]*\})", value) if part.strip()]


def _glob_regex(glob: str) -> re.Pattern[str]:
    out = []
    tokens = re.split(r"(\*\*/|\*\*|\*|\?|\{[^{}]*\})", glob)
    fixed = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    for token in tokens:
        if token in fixed:
            out.append(fixed[token])
        elif token.startswith("{") and token.endswith("}"):
            out.append("(?:" + "|".join(re.escape(part) for part in token[1:-1].split(",")) + ")")
        else:
            out.append(re.escape(token))
    return re.compile("".join(out))


def applies_to(text: str, changed: list[str]) -> bool:
    """Whether a path-scoped instruction file covers a changed path. No ``applyTo`` covers all."""
    front = re.match(r"\ufeff?---\r?\n(.*?)\r?\n---", text, re.DOTALL)
    scope = (
        re.search(r"^applyTo:[ \t]*(.+?)[ \t]*$", front.group(1), re.MULTILINE) if front else None
    )
    if scope is None:
        return True
    for glob in _split_globs(scope.group(1).strip("'\"")):
        pattern = _glob_regex(glob.strip("'\""))
        names = changed if "/" in glob else [path.rsplit("/", 1)[-1] for path in changed]
        if any(pattern.fullmatch(name) for name in names):
            return True
    return False


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            check=False,
            timeout=_GIT_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise EvidenceRulesError(
            f"cannot run git to read the contributor docs: {exc}", EXIT_EXTERNAL
        ) from exc


def _docs(root: Path, base_ref: str) -> list[tuple[str, str]]:
    """``(path, sha)`` for each contributor doc that is a regular file at ``base_ref``."""
    entries: list[bytes] = []
    for args in ((base_ref,), ("-r", base_ref, "--", ".github", "docs")):
        listing = _git(root, "ls-tree", "--full-tree", "--long", "-z", *args)
        if listing.returncode != 0:
            detail = listing.stderr.decode("utf-8", "replace").strip()
            raise EvidenceRulesError(f"cannot list {base_ref!r}: {detail}", EXIT_EXTERNAL)
        entries += listing.stdout.split(b"\0")
    docs = []
    for entry in entries:
        meta, _, name = entry.decode("utf-8", "replace").partition("\t")
        fields = meta.split()
        if len(fields) != _LS_TREE_FIELDS or not _DOC_RE.fullmatch(name):
            continue
        mode, _kind, sha, size = fields
        if mode in _REGULAR_BLOB_MODES and size.isdigit() and int(size) <= _MAX_DOC_BYTES:
            docs.append((name, sha))
    return docs


def _changed_paths(root: Path, base_ref: str) -> list[str] | None:
    """Paths the branch changes, or None when git cannot compare it to the base."""
    diff = _git(root, "diff", "--name-only", "--no-renames", "-z", f"{base_ref}...HEAD")
    if diff.returncode != 0:
        return None
    return [path for path in diff.stdout.decode("utf-8", "replace").split("\0") if path]


def find_rules(root: Path, base_ref: str) -> Report:
    """Read the contributor docs at ``base_ref`` and return the proof they ask for.

    A path-scoped instruction file counts only when it covers a changed path.
    When git cannot name the changed paths, those files are skipped and
    ``Report.scoped`` is False.
    """
    places: dict[str, list[str]] = {}
    changed = _changed_paths(root, base_ref)
    for path, sha in _docs(root, base_ref):
        blob = _git(root, "cat-file", "blob", sha)
        if blob.returncode != 0:
            raise EvidenceRulesError(f"cannot read {path} at {base_ref!r}", EXIT_EXTERNAL)
        text = blob.stdout.decode("utf-8", "replace")
        if path.startswith(_SCOPED_DOC_PREFIX) and (
            changed is None or not applies_to(text, changed)
        ):
            continue
        for line, rule in rules_in(text):
            places.setdefault(rule, []).append(f"{path}:{line}")
    rules = tuple(Rule(text, tuple(where)) for text, where in places.items())
    return Report(rules, changed is not None)


def render_section(report: Report) -> str:
    """The ``## Required evidence`` section for a PR body, or "" when no rule was found."""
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


def _resolve_base(root: Path, base: str | None) -> str:
    if base is None:
        head = _git(root, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
        base = head.stdout.decode("utf-8", "replace").strip() or _FALLBACK_BASE_REF
    known = not base.startswith("-") and base.strip()
    if not known or _git(root, "rev-parse", "--verify", "-q", f"{base}^{{commit}}").returncode:
        raise EvidenceRulesError(
            f"base ref {base!r} is not a commit in this clone; fetch it or pass --base <ref>",
            EXIT_CONFIG,
        )
    return base


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="List the proof this repository's contributor docs ask for in a PR description."
    )
    parser.add_argument("--base", help="base ref to read the docs from (default: origin's default)")
    parser.add_argument("--repo-root", type=Path, default=Path(), help="checkout to read")
    parser.add_argument("--json", action="store_true", help="print one JSON object")
    args = parser.parse_args(argv)
    try:
        base = _resolve_base(args.repo_root, args.base)
        report = find_rules(args.repo_root, base)
    except EvidenceRulesError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return exc.code
    if args.json:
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
