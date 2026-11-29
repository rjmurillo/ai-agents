"""Pins the always-on preamble carried by every shipped skill (issue #7885).

Claude Code plugins have no rules component, so ``src/claude/rules/*.md`` never
loads for a plugin user. ``templates/skills/partials/always-on-preamble.mustache``
restates the core rules and each shipped skill template includes it, so the text
reaches the model through the inline SKILL.md body.

Two checks:

- Reach: every shipped rendered ``src/claude/skills/<name>/SKILL.md`` contains the
  preamble marker. A repo-local skill (``skill_distribution.is_repo_local``) is not
  required to.
- Drift: partial items 1, 2 and 4 to 7 are ``core`` items copied verbatim and must
  still appear verbatim in ``templates/rules/core.md``. Each anchor phrase from the
  condensed items must still appear in its source rule. When either check fails,
  review the preamble against the new rule text.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "build" / "scripts"))

from skill_distribution import is_repo_local  # noqa: E402

PARTIAL = REPO_ROOT / "templates" / "skills" / "partials" / "always-on-preamble.mustache"
RULES_DIR = REPO_ROOT / "templates" / "rules"
SKILLS_DIR = REPO_ROOT / "src" / "claude" / "skills"
MARKER = "**Always-on rules.**"
MAX_PARTIAL_BYTES = 3_000

# Shipped skills that do not carry the preamble yet (issue #7885). Each needs
# sections moved into references/ to fit the size and instruction-bytes gates,
# and ADR-127 decision 7 gates that move on eval evidence. A follow-up change
# adds them with that evidence; remove a name here when its skill gains the
# include.
DEFERRED = frozenset(
    {
        "ai-agents-external-claims",
        "autoplan",
        "build",
        "chestertons-fence",
        "code-qualities-assessment",
        "doc-accuracy",
        "orphan-ref-validator",
        "pr-comment-responder",
        "pr-review",
        "push-pr",
        "review",
        "security-review",
        "ship",
        "skill-bootstrap",
        "skill-doctor",
        "skillforge",
        "skillopt",
        "test",
        "threat-modeling",
    }
)

# (anchor phrase, source rule file). Each appears verbatim in BOTH the partial
# and the source rule.
ANCHORS = [
    ("NOT RUN", "core.md"),
    ("FAILED", "core.md"),
    ("UNAVAILABLE", "core.md"),
    ("Git identity cannot prove a human acted", "universal.md"),
    ("Co-Authored-By:", "universal.md"),
    ("force-push", "universal.md"),
    ("three failed attempts", "universal.md"),
    ("A question or problem report authorizes no change", "core.md"),
    ("skip hooks", "core.md"),
    ("commit secrets", "core.md"),
]

# Partial items copied verbatim from templates/rules/core.md. Item 3 adds one
# clause core does not state (ADR-130 decision 4), so it is anchored instead.
VERBATIM_ITEMS = (1, 2, 4, 5, 6, 7)


def missing_marker(skill_md_texts: dict[str, str]) -> list[str]:
    """Return the names whose SKILL.md text lacks the preamble marker."""
    return sorted(name for name, text in skill_md_texts.items() if MARKER not in text)


def _shipped_skill_texts() -> dict[str, str]:
    texts: dict[str, str] = {}
    for skill_md in sorted(SKILLS_DIR.glob("*/SKILL.md")):
        name = skill_md.parent.name
        if is_repo_local(REPO_ROOT, name) or name in DEFERRED:
            continue
        texts[name] = skill_md.read_text(encoding="utf-8")
    return texts


def test_every_shipped_skill_carries_the_preamble() -> None:
    texts = _shipped_skill_texts()
    assert texts, f"no shipped skills found under {SKILLS_DIR}"
    assert missing_marker(texts) == []


def test_deferred_list_does_not_grow() -> None:
    """ADR-130 decision 1 names 19 deferred skills; a new entry needs a record edit."""
    assert len(DEFERRED) <= 19


def test_deferred_skills_are_shipped_and_still_lack_the_preamble() -> None:
    """A stale DEFERRED entry fails, so the list shrinks as skills gain the include."""
    for name in sorted(DEFERRED):
        skill_md = SKILLS_DIR / name / "SKILL.md"
        assert skill_md.is_file(), f"{name} is not a shipped skill"
        assert MARKER not in skill_md.read_text(encoding="utf-8"), (
            f"{name} now carries the preamble; remove it from DEFERRED"
        )


def test_checker_flags_a_skill_without_the_marker() -> None:
    texts = {"has": f"# T\n\n{MARKER} body\n", "lacks": "# T\n\nno preamble\n"}
    assert missing_marker(texts) == ["lacks"]


def test_checker_passes_when_all_carry_the_marker() -> None:
    assert missing_marker({"a": MARKER, "b": f"x {MARKER} y"}) == []


def test_checker_handles_empty_input() -> None:
    assert missing_marker({}) == []


def test_repo_local_skills_are_not_required_to_carry_the_preamble() -> None:
    local = [
        p.parent.name
        for p in (REPO_ROOT / ".claude" / "skills").glob("*/SKILL.md")
        if is_repo_local(REPO_ROOT, p.parent.name)
    ]
    assert local, "expected at least one repo-local skill"
    assert all(not (SKILLS_DIR / name).exists() for name in local)


def preamble_block() -> str:
    """Return the preamble text as it renders, without the mustache comment."""
    lines = PARTIAL.read_text(encoding="utf-8").splitlines()
    return "\n".join(line for line in lines if not line.startswith("{{!")).strip()


def strip_preamble(text: str) -> str:
    """Remove the rendered preamble so a skill's own checks see only its body.

    A per-skill line cap or step-count check measures the skill's own text.
    The shared preamble is owned and measured here, and the repository-wide
    size gates still count it.
    """
    return text.replace(preamble_block() + "\n\n", "", 1)


def test_strip_preamble_removes_the_rendered_block() -> None:
    body = "# Spec\n\n" + preamble_block() + "\n\n## Step 1\n"
    assert strip_preamble(body) == "# Spec\n\n## Step 1\n"


def test_strip_preamble_leaves_text_without_the_block() -> None:
    body = "# Spec\n\n10. A real tenth step\n"
    assert strip_preamble(body) == body


def test_strip_preamble_matches_a_rendered_shipped_skill() -> None:
    rendered = (SKILLS_DIR / "spec" / "SKILL.md").read_text(encoding="utf-8")
    stripped = strip_preamble(rendered)
    assert MARKER in rendered
    assert MARKER not in stripped
    assert (
        len(rendered.splitlines()) - len(stripped.splitlines())
        == len(preamble_block().splitlines()) + 1
    )


def missing_anchors(partial: str, source: str, anchors: list[str]) -> list[str]:
    """Return the anchors absent from the partial or from the source rule text."""
    return [a for a in anchors if a not in partial or a not in source]


def partial_items(partial: str) -> dict[int, str]:
    """Map each numbered partial item to its text after the ``N. `` prefix."""
    return {
        int(m.group(1)): m.group(2)
        for m in re.finditer(r"^(\d+)\. (.+)$", partial, flags=re.MULTILINE)
    }


@pytest.mark.parametrize(("anchor", "rule"), ANCHORS)
def test_anchor_appears_in_partial_and_source_rule(anchor: str, rule: str) -> None:
    """When an anchor leaves its source, review the preamble against the new rule text."""
    partial = PARTIAL.read_text(encoding="utf-8")
    source = (RULES_DIR / rule).read_text(encoding="utf-8")
    assert missing_anchors(partial, source, [anchor]) == [], (
        f"{anchor!r} missing from the partial or templates/rules/{rule}; "
        "review the preamble against the new rule text"
    )


@pytest.mark.parametrize("item", VERBATIM_ITEMS)
def test_verbatim_item_still_matches_core(item: int) -> None:
    items = partial_items(PARTIAL.read_text(encoding="utf-8"))
    core = (RULES_DIR / "core.md").read_text(encoding="utf-8")
    assert item in items, f"partial item {item} is missing"
    assert items[item] in core, (
        f"partial item {item} no longer matches templates/rules/core.md; "
        "review the preamble against the new rule text"
    )


def test_anchor_check_flags_an_anchor_missing_from_the_source(tmp_path: Path) -> None:
    rule = tmp_path / "core.md"
    rule.write_text("no anchors here", encoding="utf-8")
    partial = PARTIAL.read_text(encoding="utf-8")
    assert missing_anchors(partial, rule.read_text(encoding="utf-8"), ["NOT RUN"]) == ["NOT RUN"]


def test_anchor_check_flags_an_anchor_missing_from_the_partial() -> None:
    assert missing_anchors("partial text", "NOT RUN here", ["NOT RUN"]) == ["NOT RUN"]


def test_anchor_check_passes_when_both_carry_the_anchor() -> None:
    assert missing_anchors("x NOT RUN", "NOT RUN y", ["NOT RUN"]) == []


def test_partial_items_parses_numbered_lines() -> None:
    assert partial_items("intro\n1. one\n2. two\n- bullet\n") == {1: "one", 2: "two"}


def test_verbatim_check_flags_an_edited_item() -> None:
    items = partial_items("1. Claim only what evidence shows.\n")
    assert items[1] not in "1. Claim what evidence shows."


def test_partial_stays_within_the_byte_budget() -> None:
    size = len(PARTIAL.read_bytes())
    assert size <= MAX_PARTIAL_BYTES, f"{size} bytes exceeds {MAX_PARTIAL_BYTES}"
