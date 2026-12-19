"""Report overdue review dates in skill references the branch changes."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

import yaml
from checks_common import resolve_default_base_ref

from scripts.hook_utilities.frontmatter_block import split_frontmatter
from scripts.validation.evidence import (
    REASON_ADVISORY_FINDINGS,
    REASON_BASE_REF_UNRESOLVED,
    REASON_LISTING_FAILED,
    CheckOutcome,
)
from scripts.validation.skill_rewrite_skills import Git, GitError

if TYPE_CHECKING:
    from pathlib import Path

_VALIDATOR = "validate_skill_reference_review"
_SCOPE = "changed canonical skill references"
_REFERENCES = ":(glob)src/claude/skills/*/references/**/*.md"
_CALENDAR_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_DATE_TAGS = {"tag:yaml.org,2002:str", "tag:yaml.org,2002:timestamp"}


def _review_date_scalar(content: str) -> str:
    frontmatter = split_frontmatter(content)
    if not frontmatter.found:
        return ""
    # Read YAML nodes so malformed typed scalars cannot raise during construction.
    try:
        metadata = yaml.compose(frontmatter.raw, Loader=yaml.SafeLoader)
    except (yaml.YAMLError, RecursionError):
        return ""
    entries = metadata.value if isinstance(metadata, yaml.MappingNode) else ()
    values = [
        value
        for key, value in entries
        if isinstance(key, yaml.ScalarNode) and key.value == "review-by"
    ]
    match values:
        case [yaml.ScalarNode(tag=tag, value=str(value))] if tag in _DATE_TAGS:
            return value
        case _:
            return ""


def _review_date(content: str) -> date | None:
    value = _review_date_scalar(content)
    if not _CALENDAR_DATE.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def validate_skill_reference_review(repo_root: Path, *, today: date | None = None) -> CheckOutcome:
    """Warn when a changed Markdown reference's frontmatter date has passed.

    Returns:
        A clean, advisory, incomplete, or skipped result for the scan.
    """
    base = resolve_default_base_ref(repo_root)
    if base is None:
        return CheckOutcome.skipped(_VALIDATOR, reason=REASON_BASE_REF_UNRESOLVED, scope=_SCOPE)
    git = Git(repo_root)
    today = today if today is not None else datetime.now(UTC).date()
    try:
        names = git.text(
            "diff",
            "--name-only",
            "-z",
            "--find-renames",
            "--diff-filter=ACMRT",
            f"{base}...HEAD",
            "--",
            _REFERENCES,
        )
        paths = sorted(filter(None, names.split("\0")))
        dates = [
            (path, _review_date(git.blob("HEAD", path).decode("utf-8", "replace")))
            for path in paths
        ]
    except GitError as exc:
        return CheckOutcome.blocked(
            _VALIDATOR, reason=REASON_LISTING_FAILED, scope=_SCOPE, detail=str(exc)
        )
    findings = 0
    for path, due in dates:
        if due is not None and due < today:
            print(
                f"{path}: review-by {due} is past due. "
                "Review the reference before updating the date."
            )
            findings += 1
    if findings:
        return CheckOutcome.failed(
            _VALIDATOR,
            reason=REASON_ADVISORY_FINDINGS,
            revision="HEAD",
            scope=_SCOPE,
            examined=len(paths),
            findings=findings,
            detail="Review overdue references before extending their review-by dates.",
        )
    return CheckOutcome.passed(_VALIDATOR, revision="HEAD", scope=_SCOPE, examined=len(paths))
