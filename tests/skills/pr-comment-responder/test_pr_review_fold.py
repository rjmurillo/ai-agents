"""Contract tests for the pr-review fold into pr-comment-responder.

The `pr-review` skill folded into `pr-comment-responder`. The merge-verdict
procedure now lives in `references/pr-review.md`, and the completion-gate
config and trust-boundary note moved beside it. These tests pin the three
things a later edit can break without any other gate noticing: the moved
paths, the verdict-only rule, and the routing text in the parent.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[3]
_PARENT = _ROOT / "src" / "claude" / "skills" / "pr-comment-responder"
_REFERENCE = _PARENT / "references" / "pr-review.md"
_CONFIG = _PARENT / "pr-review-config.yaml"
_TRUST = _PARENT / "references" / "trust-boundary.md"
_TEMPLATE = _ROOT / "templates" / "skills" / "pr-comment-responder.SKILL.md.tmpl"
_RENDERED = [
    _ROOT / ".claude" / "skills" / "pr-comment-responder",
    _ROOT / "src" / "copilot-cli" / "skills" / "pr-comment-responder",
]
_DESCRIPTION_CAP = 200


def _require(condition: object, message: object = "") -> None:
    if not condition:
        raise AssertionError(str(message))


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _description(template: str) -> str:
    match = re.search(r'^description: "(.*)"$', template, flags=re.MULTILINE)
    if match is None:
        raise AssertionError("the template has no description line")
    return match.group(1).replace('\\"', '"')


def test_the_retired_skill_leaves_no_tree_behind() -> None:
    _require(not (_ROOT / "src" / "claude" / "skills" / "pr-review").exists())
    _require(not (_ROOT / "templates" / "skills" / "pr-review.SKILL.md.tmpl").exists())
    _require(not (_ROOT / "docs" / "skills" / "pr-review.md").exists())


@pytest.mark.parametrize("path", [_REFERENCE, _CONFIG, _TRUST])
def test_the_moved_files_exist_under_the_parent(path: Path) -> None:
    _require(path.is_file(), f"{path} is missing")


@pytest.mark.parametrize("root", _RENDERED, ids=["claude-install", "copilot-cli"])
def test_each_rendered_tree_carries_the_moved_files(root: Path) -> None:
    for relative in (
        "pr-review-config.yaml",
        "references/pr-review.md",
        "references/trust-boundary.md",
    ):
        _require((root / relative).is_file(), f"{root / relative} is missing")


def test_the_dispatcher_default_points_at_the_parent_config() -> None:
    gate = _text(
        _ROOT / "src" / "claude" / "skills" / "github" / "scripts" / "pr" / "run_completion_gate.py"
    )
    _require("skills/pr-comment-responder/pr-review-config.yaml" in gate)
    _require("skills/pr-review/" not in gate)


def test_the_resolver_in_the_reference_names_the_parent_config() -> None:
    body = _text(_REFERENCE)
    _require("skills/pr-comment-responder/pr-review-config.yaml" in body)
    _require("skills/pr-review/pr-review-config.yaml" not in body)


def test_a_verdict_only_request_skips_the_thread_loop() -> None:
    body = _text(_REFERENCE)
    row = next(line for line in body.splitlines() if line.startswith("| Verdict only"))
    _require("Step 0, then the Completion Gate" in row)
    _require("Skip Steps 3 to 5" in row)
    _require("Reply to no thread" in row)
    _require("push nothing" in row)
    _require("create no worktree" in row)
    _require("A verdict request alone never starts the thread loop." in body)


def test_one_pr_with_no_verdict_stays_in_the_parent_skill() -> None:
    body = _text(_REFERENCE)
    row = next(line for line in body.splitlines() if line.startswith("| Threads of one PR"))
    _require("`SKILL.md` only" in row)


def test_the_parent_keeps_both_triggers_and_both_exclusions() -> None:
    description = _description(_text(_TEMPLATE))
    _require("Respond to PR review comments" in description)
    _require("/pr-review 1234" in description)
    _require("tell me if it can merge" in description)
    _require("(use pr-autofix)" in description)
    _require("(use review)" in description)
    _require("use pr-review" not in description, "the description still names the retired skill")


def test_the_parent_description_stays_within_the_cap() -> None:
    _require(len(_description(_text(_TEMPLATE))) <= _DESCRIPTION_CAP)


def test_the_parent_skill_routes_to_the_reference() -> None:
    template = _text(_TEMPLATE)
    _require("[references/pr-review.md](references/pr-review.md)" in template)
    triggers = template[template.index("## Triggers") :]
    _require("pr-review 1234" in triggers)


def test_the_trust_note_points_at_the_reference() -> None:
    _require("references/pr-review.md" in _text(_TRUST))


def test_neither_moved_file_has_dashes() -> None:
    for path in (_REFERENCE, _TRUST, _CONFIG):
        body = _text(path)
        _require(chr(0x2014) not in body, path)
        _require(chr(0x2013) not in body, path)
