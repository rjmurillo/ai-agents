"""The architect status tables agree with the design review gate.

Each table tells the architect, or a reader, which ``blocking`` value goes with a
status. ``BLOCKING_VERDICTS`` in the gate script decides which verdict can block a
merge. It blocks only at a priority in ``BLOCKING_PRIORITIES`` (ADR-051).
"""

from __future__ import annotations

import re
import runpy
from pathlib import Path

import pytest
import tomllib

from tests.lib.expectations import expect, expect_equal, expect_in, expect_not_in

_ROOT = Path(__file__).resolve().parents[2]
_GATE = runpy.run_path(str(_ROOT / ".github/scripts/check_design_review_gate.py"))
_VALIDATOR = runpy.run_path(str(_ROOT / "scripts/validation/validate_design_review.py"))
_VALID = _VALIDATOR["_VALID_STATUSES"]
_TABLES = (
    "templates/agents/partials/architect-lock-in-levels-defined.mustache",
    "templates/agents/architect.shared.md",
    "src/claude/agents/architect.md",
    "src/codex/agents/architect.toml",
    "src/copilot-cli/agents/architect.agent.md",
    "src/cursor/agents/architect.md",
    "src/muse/agents/architect.md",
    "src/vs-code-agents/architect.agent.md",
    "docs/agents/architect.md",
)
# The docs page has the table but not the review template with the ``status:`` line.
_ENUM_FILES = (
    *(path for path in _TABLES if not path.startswith("docs/")),
    ".project-toolkit/architecture/DESIGN-REVIEW-template.md",
)
_ENUM = re.compile(r"^status: .*?([A-Z_]+(?: \| [A-Z_]+)+)", re.MULTILINE)
_ROW = re.compile(r"^\| [*`]+([A-Z_]+)[*`]+ \| (.+) \| `?(true|false)`? \|$", re.MULTILINE)
# Any markup: a status row that _ROW cannot parse must fail, not disappear.
_STATUS_CELL = re.compile(
    rf"^\|[\s*`]*({'|'.join(sorted(_VALID))})[\s*`]*\|",
    re.MULTILINE,
)
_TEMPLATE = _ROOT / ".project-toolkit/architecture/DESIGN-REVIEW-template.md"


def _text(path: str) -> str:
    text = (_ROOT / path).read_text(encoding="utf-8")
    if path.endswith(".toml"):
        return str(tomllib.loads(text)["developer_instructions"])
    return text


def _rows(path: str) -> list[tuple[str, str, str]]:
    return _ROW.findall(_text(path))


def test_every_architect_copy_with_a_status_table_is_checked() -> None:
    found = {
        path.relative_to(_ROOT).as_posix()
        for top in ("docs", "src", "templates")
        for path in (_ROOT / top).rglob("architect*")
        if path.is_file()
    }
    expect_equal({path for path in found if _STATUS_CELL.search(_text(path))}, set(_TABLES))


@pytest.mark.parametrize("path", _TABLES)
def test_each_status_row_has_the_blocking_value_of_the_gate(path: str) -> None:
    rows = _rows(path)
    expect_equal(sorted(status for status, _, _ in rows), sorted(_VALID))
    expect_equal(sorted(_STATUS_CELL.findall(_text(path))), sorted(_VALID))
    table = {status: blocking == "true" for status, _, blocking in rows}
    expect_equal(table, {status: status in _GATE["BLOCKING_VERDICTS"] for status in _VALID})


@pytest.mark.parametrize("path", _TABLES)
def test_needs_changes_row_does_not_say_that_work_can_proceed(path: str) -> None:
    meaning = next(text for status, text, _ in _rows(path) if status == "NEEDS_CHANGES")
    expect_not_in("proceed", meaning)
    expect_in("before merge", meaning)


@pytest.mark.parametrize("path", _TABLES)
def test_concerns_row_sends_a_required_fix_to_needs_changes(path: str) -> None:
    meaning = next(text for status, text, _ in _rows(path) if status == "CONCERNS")
    expect_equal(
        re.sub(r"[`*]", "", meaning),
        "Optional follow-up only. A fix needed before merge is NEEDS_CHANGES",
    )


@pytest.mark.parametrize("path", _ENUM_FILES)
def test_the_status_line_of_the_review_template_offers_each_status(path: str) -> None:
    enums = _ENUM.findall(_text(path))
    expect_equal([sorted(enum.split(" | ")) for enum in enums], [sorted(_VALID)])


def test_readme_lists_each_status_of_the_architect() -> None:
    lines = (_ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    row = next(line for line in lines if line.startswith("| **architect** |"))
    listed = re.search(r"design reviews \(([A-Z_ /]+)\)", row)
    expect_equal(sorted(listed.group(1).split(" / ")) if listed else [], sorted(_VALID))


def test_template_gate_rule_has_the_statuses_and_priorities_of_the_gate() -> None:
    lines = _TEMPLATE.read_text(encoding="utf-8").splitlines()
    rule = next(line for line in lines if line.endswith("**merge blocked**"))
    expect_equal(
        set(re.findall(r"`([A-Z_]+[0-9]?)`", rule)),
        _GATE["BLOCKING_VERDICTS"] | _GATE["BLOCKING_PRIORITIES"],
    )


@pytest.mark.parametrize("path", _TABLES)
def test_the_ci_line_names_the_statuses_and_priorities_of_the_gate(path: str) -> None:
    line = next(text for text in _text(path).splitlines() if "`synthesis-panel-gate.yml`" in text)
    rule = re.search(r"when (?:the|a) verdict is ([^.]+)\.", line)
    expect_equal(
        set(re.findall(r"[A-Z_]{4,}|P[0-9]", rule.group(1))) if rule else set(),
        _GATE["BLOCKING_VERDICTS"] | _GATE["BLOCKING_PRIORITIES"],
    )


@pytest.mark.parametrize("priority", ["P0", "P1", "P2"])
@pytest.mark.parametrize("blocking", ["true", "false"])
def test_needs_changes_blocks_only_at_p0_or_p1_and_stays_valid(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], priority: str, blocking: str
) -> None:
    review = tmp_path / ".project-toolkit/architecture/DESIGN-REVIEW-sample.md"
    review.parent.mkdir(parents=True)
    review.write_text(
        f"---\nstatus: NEEDS_CHANGES\npriority: {priority}\nblocking: {blocking}\n"
        "reviewer: architect\ndate: 2027-01-01\n---\n\n# Review\n",
        encoding="utf-8",
    )
    blocks = priority != "P2"
    expect_equal(_GATE["check_review_file"](str(review)).is_blocking, blocks)
    expect(
        _VALIDATOR["validate_design_review_frontmatter"](tmp_path),
        "the review must be valid",
    )
    out = capsys.readouterr().out
    (expect_in if blocks else expect_not_in)("1 blocking review(s) detected", out)
    warns = blocks and blocking == "false"
    (expect_in if warns else expect_not_in)("should have blocking: true", out)
