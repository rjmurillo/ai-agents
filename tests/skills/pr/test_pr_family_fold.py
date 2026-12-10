"""Contract tests for the pr family fold into the new pr skill.

ADR-131 Decision 5 folds `pr-comment-responder`, `pr-babysit`,
`maintainer-review`, `reviewer-findings`, `takeover`, and `modernize` into one driver
skill, `pr`.
The driver routes to one procedure file per former skill under `references/`.
These tests pin what a later edit can break without another gate noticing:
the description cap and its triggers, the procedure table, the moved files in
every rendered tree, the retired trees, the capability ownership, and the
retargeted routing queries.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.require_support import require
from tests.skills.fold_contract_support import (
    frontmatter_description,
    read_text,
    require_retired_skill_sources_absent,
    require_retired_skill_tree_absent,
)

# Any value a test checks.
_Value = Any


def _verify(condition: _Value, message: str = "requirement failed") -> None:
    """Fail the test with message unless condition is truthy.

    Args:
        condition: The value that must be truthy.
        message: The failure text.
    """
    require(condition, message)


_ROOT = Path(__file__).resolve().parents[3]
_DESCRIPTION_CAP = 200
# The Copilot listing cost of one entry is 93 plus the name plus the
# description. At the 200-character description cap, `pr` costs 295.
_LISTING_CAP = 295
_LISTING_OVERHEAD = 93
_DRIVER_BYTE_CAP = 12 * 1024
_TEMPLATE = _ROOT / "templates" / "skills" / "pr.SKILL.md.tmpl"
_RETIRED = (
    "pr-comment-responder",
    "maintainer-review",
    "pr-babysit",
    "reviewer-findings",
    "takeover",
    "modernize",
)
_RENDERED_ROOTS = [
    _ROOT / ".claude" / "skills",
    _ROOT / "src" / "claude" / "skills",
    _ROOT / "src" / "codex" / "skills",
    _ROOT / "src" / "copilot-cli" / "skills",
    _ROOT / "src" / "cursor" / "skills",
    _ROOT / "src" / "muse" / "skills",
    _ROOT / "src" / "hermes" / "project-toolkit-delivery" / "skills",
]
_RETIRED_ROOTS = [*_RENDERED_ROOTS, _ROOT / ".agents" / "skills"]
_PROCEDURES = {
    "respond": "references/respond.md",
    "reviewer findings": "references/reviewer-findings.md",
    "babysit": "references/babysit.md",
    "takeover": "references/takeover.md",
    "modernize": "references/modernize.md",
    "maintainer decision": "references/maintainer-decision.md",
}
# templates/platforms/hermes.yaml lists this file under excludedFiles.
_HERMES_EXCLUDED = frozenset({"references/rule-lossless-queue-reads.md"})
# Floors, not counts: 24 routing rows and 49 eval cases moved in the fold.
_MIN_ROUTING_QUERIES = 20
_MIN_EVAL_CASES = 45
_MOVED_FILES = (
    *_PROCEDURES.values(),
    "references/pr-review.md",
    "references/review-conversation.md",
    "references/rule-lossless-queue-reads.md",
    "pr-review-config.yaml",
    "scripts/cluster_threads.py",
    "scripts/check_publication.py",
    "references/babysit.md",
    "references/pr-autofix.md",
    "references/post-merge-cleanup.md",
    "references/merge-check-exit-codes.md",
    "references/extension-points.md",
    "scripts/pr_wait.py",
    "scripts/pr_wait_state.py",
    "scripts/pr_wait_activity.py",
)


def _frontmatter(text: str) -> dict[str, _Value]:
    return yaml.safe_load(text.split("---", 2)[1])


def test_description_stays_within_both_caps() -> None:
    description = frontmatter_description(read_text(_TEMPLATE))
    _verify(
        len(description) <= _DESCRIPTION_CAP,
        f"description is {len(description)} chars, cap {_DESCRIPTION_CAP}",
    )
    listing = _LISTING_OVERHEAD + len("pr") + len(description)
    _verify(listing <= _LISTING_CAP, f"listing entry is {listing} chars, cap {_LISTING_CAP}")


def test_description_names_each_procedure_and_the_exclusion() -> None:
    description = frontmatter_description(read_text(_TEMPLATE))
    for phrase in (
        "/pr-review 1234",
        "review comments",
        "verify findings",
        "pr_wait.py",
        "babysit/watch",
        "pr-autofix",
        "take over",
        "modernize",
        "maintainer",
        "supersede/close",
    ):
        _verify(phrase in description, f"pr description lost {phrase!r}: {description!r}")
    for name in _RETIRED:
        _verify(f"use {name}" not in description, f"description routes to retired {name}")


@pytest.mark.parametrize("procedure", sorted(_PROCEDURES))
def test_driver_table_routes_each_procedure_to_its_file(procedure: str) -> None:
    body = read_text(_TEMPLATE)
    relative = _PROCEDURES[procedure]
    rows = [ln for ln in body.splitlines() if ln.startswith("| ") and "](references/" in ln]
    row = next((ln for ln in rows if f"| {procedure} |" in ln), "")
    _verify(f"[{relative}]({relative})" in row, f"no table row links {relative}: {row!r}")


def test_maintainer_decision_stays_explicit_only_and_read_only() -> None:
    body = read_text(_TEMPLATE)
    _verify("**Maintainer decision is explicit-only.**" in body)
    _verify("writes nothing" in body)


def test_rendered_driver_fits_the_adr_127_cap() -> None:
    size = len((_ROOT / "src" / "claude" / "skills" / "pr" / "SKILL.md").read_bytes())
    _verify(size <= _DRIVER_BYTE_CAP, f"driver is {size} bytes, cap {_DRIVER_BYTE_CAP}")


def test_driver_owns_the_review_capabilities() -> None:
    capability = _frontmatter(read_text(_TEMPLATE))["metadata"]["capability"]
    _verify(set(capability["owns"]) == {"review-conversation", "review-thread-closure"})


def test_pr_depends_on_untrusted_content_handling() -> None:
    frontmatter = _frontmatter(read_text(_TEMPLATE))
    depends = set(frontmatter["metadata"]["capability"]["depends-on"])
    _verify("untrusted-content-handling" in depends)


@pytest.mark.parametrize("root", _RENDERED_ROOTS, ids=lambda p: str(p.relative_to(_ROOT)))
@pytest.mark.parametrize("relative", _MOVED_FILES)
def test_moved_files_ship_in_every_tree(root: Path, relative: str) -> None:
    in_hermes = root.name == "skills" and root.parent.name == "project-toolkit-delivery"
    if in_hermes and relative in _HERMES_EXCLUDED:
        pytest.skip("templates/platforms/hermes.yaml excludes this file from the pack")
    path = root / "pr" / relative
    _verify(path.is_file(), f"missing {path.relative_to(_ROOT)}")


@pytest.mark.parametrize("root", _RETIRED_ROOTS, ids=lambda p: str(p.relative_to(_ROOT)))
@pytest.mark.parametrize("name", _RETIRED)
def test_retired_skill_tree_is_absent(root: Path, name: str) -> None:
    require_retired_skill_tree_absent(root, name)


@pytest.mark.parametrize("name", _RETIRED)
def test_retired_template_page_and_cases_are_absent(name: str) -> None:
    require_retired_skill_sources_absent(name)


def test_routing_queries_target_pr_and_no_retired_skill() -> None:
    lines = (_ROOT / "evals" / "skill-description-routing" / "queries.json").read_text(
        encoding="utf-8"
    )
    rows = [
        json.loads(line.strip().rstrip(","))
        for line in lines.splitlines()
        if line.strip().startswith("{")
    ]
    skills = {row["skill"] for row in rows}
    _verify("pr" in skills, "no routing query targets pr")
    for name in _RETIRED:
        _verify(name not in skills, f"a routing query still targets {name}")
    targets = [row for row in rows if row["skill"] == "pr"]
    _verify(len(targets) >= _MIN_ROUTING_QUERIES, f"only {len(targets)} routing queries target pr")


def test_eval_cases_moved_under_pr_with_prefixed_names() -> None:
    cases = sorted(p for p in (_ROOT / "evals" / "skills" / "pr").iterdir() if p.is_dir())
    _verify(len(cases) >= _MIN_EVAL_CASES, f"only {len(cases)} pr eval cases")
    for case in cases:
        prompt = read_text(case / "prompt.md")
        _verify(f'name: "pr.{case.name}"' in prompt, f"{case.name} prompt name not repointed")
