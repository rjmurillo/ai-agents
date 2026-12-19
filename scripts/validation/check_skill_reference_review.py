"""Report overdue review dates in source skill references changed by a branch."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

import yaml
from checks_common import resolve_branch_base_ref
from skill_rewrite_skills import Git, GitError

from scripts.hook_utilities.frontmatter_block import split_frontmatter
from scripts.validation.evidence import (
    REASON_ADVISORY_FINDINGS,
    REASON_ENTRIES_UNREADABLE,
    REASON_LISTING_FAILED,
    CheckOutcome,
)

if TYPE_CHECKING:
    from pathlib import Path

_VALIDATOR = "validate_skill_reference_review"
_SCOPE = "changed src/claude/skills/*/references/**/*.md"
_PATHSPEC = ":(glob)src/claude/skills/*/references/**/*.md"
_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_DATE_TAGS = {"tag:yaml.org,2002:str", "tag:yaml.org,2002:timestamp"}


def _review_node(text: str) -> yaml.Node | None:
    # Compose the YAML nodes without converting unrelated metadata scalars.
    try:
        metadata = yaml.compose(split_frontmatter(text).raw, Loader=yaml.SafeLoader)
    except yaml.YAMLError:
        return None
    match metadata:
        case yaml.MappingNode(value=entries):
            return next(
                (
                    value
                    for key, value in reversed(entries)
                    if isinstance(key, yaml.ScalarNode) and key.value == "review-by"
                ),
                None,
            )
        case _:
            return None


def _review_date(text: str) -> date | None:
    match _review_node(text):
        case yaml.ScalarNode(tag=tag, value=value) if tag in _DATE_TAGS and _ISO_DATE.fullmatch(
            value
        ):
            try:
                return date.fromisoformat(value)
            except ValueError:
                return None
        case _:
            return None


def _scan_references(git: Git, base: str, head: str) -> CheckOutcome:
    listing = git.text(
        "diff", "--name-only", "-z", "--diff-filter=ACMRT", f"{base}...{head}", "--", _PATHSPEC
    )
    paths = [path for path in listing.split("\0") if path]
    today = datetime.now(UTC).date()
    findings = 0
    unreadable: list[str] = []
    for path in paths:
        try:
            content = git.run("cat-file", "blob", f"{head}:{path}").stdout.decode("utf-8")
            due = _review_date(content)
        except (GitError, RecursionError, UnicodeError):
            unreadable.append(path)
            continue
        if due is not None and due < today:
            print(f"  {path}: review-by {due} has passed.")
            findings += 1

    if findings:
        print("Review the references above before updating their review-by dates.")
    if unreadable:
        return CheckOutcome.blocked(
            _VALIDATOR,
            reason=REASON_ENTRIES_UNREADABLE,
            scope=_SCOPE,
            detail="could not read " + ", ".join(unreadable),
        )
    if findings:
        return CheckOutcome.failed(
            _VALIDATOR,
            reason=REASON_ADVISORY_FINDINGS,
            revision=head,
            scope=_SCOPE,
            examined=len(paths),
            findings=findings,
        )
    return CheckOutcome.passed(_VALIDATOR, revision=head, scope=_SCOPE, examined=len(paths))


def validate_skill_reference_review(repo_root: Path) -> CheckOutcome:
    """Warn about past calendar dates in committed references versus the PR base.

    Returns:
        The advisory scan outcome for the committed branch head.
    """
    base = resolve_branch_base_ref(repo_root)
    try:
        if base is not None:
            git = Git(repo_root)
            return _scan_references(git, base, git.text("rev-parse", "HEAD").strip())
    except GitError as error:
        return CheckOutcome.blocked(
            _VALIDATOR, reason=REASON_LISTING_FAILED, scope=_SCOPE, detail=str(error)
        )
    return CheckOutcome.blocked(
        _VALIDATOR, reason=REASON_LISTING_FAILED, scope=_SCOPE, detail="no base ref resolved"
    )
