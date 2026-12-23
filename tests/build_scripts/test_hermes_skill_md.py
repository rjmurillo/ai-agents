"""Tests for the ``SKILL.md`` changes of the Hermes pack build (issue #7357).

A line that names an excluded file leaves the pack copy, and a heading that the
drop leaves empty leaves with it. Front matter stays as written. The pack build
that calls this code is in ``test_hermes_packs_excluded_files.py``.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

_BUILD_SCRIPTS = Path(__file__).resolve().parent.parent.parent / "build" / "scripts"
if str(_BUILD_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_BUILD_SCRIPTS))

hermes_skill_md = importlib.import_module("hermes_skill_md")


def _expect_equal(actual: str, expected: str) -> None:
    if actual != expected:
        pytest.fail(f"expected {expected!r}, got {actual!r}")


def test_skill_md_drops_a_pointer_line_to_its_own_excluded_file() -> None:
    text = "intro\nRead [r](references/r.md) first.\nkeep me\n"

    out = hermes_skill_md.drop_excluded_pointer_lines(text, "alpha", ["alpha/references/r.md"])

    assert out == "intro\nkeep me\n"


def test_skill_md_keeps_lines_when_nothing_it_names_is_excluded() -> None:
    text = "intro\nRead [r](references/r.md) first.\n"

    out = hermes_skill_md.drop_excluded_pointer_lines(text, "alpha", ["alpha/scripts/run.py"])

    assert out == text


def test_skill_md_drops_a_cross_skill_pointer_only_when_it_names_the_owner() -> None:
    text = "Read the `beta` skill's `references/r.md`.\nOur own references/r.md stays.\n"

    out = hermes_skill_md.drop_excluded_pointer_lines(text, "alpha", ["beta/references/r.md"])

    assert out == "Our own references/r.md stays.\n"


def test_skill_md_drops_a_heading_whose_only_text_was_the_pointer() -> None:
    text = "intro\n\n## Notes\n\nRead [r](references/r.md) first.\n\n## Next\n\nkeep me\n"

    out = hermes_skill_md.drop_excluded_pointer_lines(text, "alpha", ["alpha/references/r.md"])

    _expect_equal(out, "intro\n\n## Next\n\nkeep me\n")


def test_skill_md_drops_an_emptied_heading_at_the_end_of_the_file() -> None:
    text = "intro\n\n## Notes\n\nRead [r](references/r.md) first.\n"

    out = hermes_skill_md.drop_excluded_pointer_lines(text, "alpha", ["alpha/references/r.md"])

    _expect_equal(out, "intro\n\n")


def test_skill_md_keeps_a_heading_that_still_has_text() -> None:
    text = "## Notes\n\nA rule that stays.\nRead [r](references/r.md) first.\n\n## Next\n"

    out = hermes_skill_md.drop_excluded_pointer_lines(text, "alpha", ["alpha/references/r.md"])

    _expect_equal(out, "## Notes\n\nA rule that stays.\n\n## Next\n")


def test_skill_md_keeps_a_parent_heading_whose_child_section_stays() -> None:
    text = "## Notes\n\nRead [r](references/r.md) first.\n\n### Detail\n\nkeep me\n"

    out = hermes_skill_md.drop_excluded_pointer_lines(text, "alpha", ["alpha/references/r.md"])

    _expect_equal(out, "## Notes\n\n\n### Detail\n\nkeep me\n")


@pytest.mark.parametrize("ancestors", ["## Before release\n", "# Build\n## Before release\n"])
def test_skill_md_keeps_ancestors_when_a_removed_heading_leaves_text(ancestors: str) -> None:
    text = f"{ancestors}### [Checklist](references/r.md)\nStop on failures.\n## Next\n"

    out = hermes_skill_md.drop_excluded_pointer_lines(text, "alpha", ["alpha/references/r.md"])

    _expect_equal(out, f"{ancestors}Stop on failures.\n## Next\n")


def test_skill_md_drops_a_parent_when_a_removed_heading_leaves_no_text() -> None:
    text = "## Before release\n### [Checklist](references/r.md)\n\n## Next\nkeep me\n"

    out = hermes_skill_md.drop_excluded_pointer_lines(text, "alpha", ["alpha/references/r.md"])

    _expect_equal(out, "## Next\nkeep me\n")


@pytest.mark.parametrize("false_close", ["~~~", "~~~~ trailing text", "    ~~~~", "\t~~~~"])
def test_skill_md_keeps_the_fence_open_until_a_valid_close(false_close: str) -> None:
    fence = f"~~~~text\n{false_close}\n# Code\n~~~~\n"
    text = f"{fence}# Real\nRead references/r.md\n"

    out = hermes_skill_md.drop_excluded_pointer_lines(text, "alpha", ["alpha/references/r.md"])

    _expect_equal(out, fence)


def test_skill_md_keeps_a_heading_that_was_empty_before_the_drop() -> None:
    text = "## Empty\n\n## Notes\n\nkeep me\nRead [r](references/r.md) first.\n"

    out = hermes_skill_md.drop_excluded_pointer_lines(text, "alpha", ["alpha/references/r.md"])

    _expect_equal(out, "## Empty\n\n## Notes\n\nkeep me\n")


def test_skill_md_keeps_an_empty_heading_before_an_emptied_sibling() -> None:
    pointer = "Read [r](references/r.md) first.\n"
    text = f"# T\n\n## Empty\n\n## Notes\n\n{pointer}\n## Next\n\nkeep me\n"

    out = hermes_skill_md.drop_excluded_pointer_lines(text, "alpha", ["alpha/references/r.md"])

    _expect_equal(out, "# T\n\n## Empty\n\n## Next\n\nkeep me\n")


def test_skill_md_keeps_a_parent_whose_other_child_was_empty_before_the_drop() -> None:
    child = "### Empty\n\n### Detail\n\nRead [r](references/r.md) first.\n"
    text = f"## Notes\n\n{child}\n## Next\n\nkeep me\n"

    out = hermes_skill_md.drop_excluded_pointer_lines(text, "alpha", ["alpha/references/r.md"])

    _expect_equal(out, "## Notes\n\n### Empty\n\n## Next\n\nkeep me\n")


def test_skill_md_does_not_read_a_fenced_comment_as_a_heading() -> None:
    text = (
        "## Notes\n\n```bash\n# a shell comment\n```\nRead [r](references/r.md) first.\n\n## Next\n"
    )

    out = hermes_skill_md.drop_excluded_pointer_lines(text, "alpha", ["alpha/references/r.md"])

    _expect_equal(out, "## Notes\n\n```bash\n# a shell comment\n```\n\n## Next\n")


def test_skill_md_closes_a_fence_only_on_its_own_marker() -> None:
    fence = "~~~text\n```\n~~~\n"
    text = f"## Notes\n\nkeep me\n\n{fence}\n# Real\n\nRead [r](references/r.md) first.\n"

    out = hermes_skill_md.drop_excluded_pointer_lines(text, "alpha", ["alpha/references/r.md"])

    _expect_equal(out, "## Notes\n\nkeep me\n\n~~~text\n```\n~~~\n\n")


def test_skill_md_drops_a_parent_heading_whose_only_child_section_went() -> None:
    child = "### Detail\n\nRead [r](references/r.md) first.\n"
    text = f"intro\n\n## Notes\n\n{child}\n## Next\n\nkeep me\n"

    out = hermes_skill_md.drop_excluded_pointer_lines(text, "alpha", ["alpha/references/r.md"])

    _expect_equal(out, "intro\n\n## Next\n\nkeep me\n")


@pytest.mark.parametrize(
    "frontmatter",
    [
        pytest.param(
            "---\nname: alpha\ndescription: Holds references/r.md for authors.\n---\n",
            id="standard-fence",
        ),
        pytest.param(
            "---\nname: alpha\ndescription: |\n  section\n  ---\n  Holds references/r.md.\n---\n",
            id="indented-dashes-in-block-scalar",
        ),
        pytest.param(
            "----\nname: alpha\ndescription: Holds references/r.md.\n----\n",
            id="four-dash-fence",
        ),
    ],
)
def test_skill_md_keeps_frontmatter_that_names_an_excluded_file(frontmatter: str) -> None:
    text = f"{frontmatter}Read [r](references/r.md).\nbody\n"

    out = hermes_skill_md.drop_excluded_pointer_lines(text, "alpha", ["alpha/references/r.md"])

    assert out == f"{frontmatter}body\n"
