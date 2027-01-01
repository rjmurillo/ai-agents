"""Contract for the named checks, the finding kinds, and the Not run section.

The axis prompts own the checks. ``resources/finding-severity.md`` owns the kind
words and the section that closes a report. The tests parse those files, so they
fail when a check moves or a kind is duplicated, not only when a sentence changes.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from ai_review_common.verdict import extract_verdict

from tests.lib.expectations import expect, expect_equal, expect_in, expect_not_in

ROOT = Path(__file__).resolve().parents[3]
REVIEW = ROOT / "src" / "claude" / "skills" / "review"
QA = REVIEW / "references" / "qa.md"
CODE_QUALITY = REVIEW / "references" / "code-quality.md"
LABELS = REVIEW / "resources" / "finding-severity.md"
AXIS_SELECTION = REVIEW / "resources" / "axis-selection.md"
PR_QUALITY = REVIEW / "resources" / "pr-quality.md"
TEMPLATE = ROOT / "templates" / "skills" / "review.SKILL.md.tmpl"
MIRRORS = [
    ROOT / "src" / name / "skills" / "review"
    for name in ("copilot-cli", "codex", "cursor", "muse", "hermes/project-toolkit-delivery")
]
_KIND_ROW = re.compile(r"^\| `(?P<kind>[^`]+)` \| (?P<mistake>[^|]+) \|$", re.MULTILINE)


def _section(text: str, heading: str) -> str:
    """Cut out the body under *heading*.

    Returns:
        The text up to the next heading of the same or a higher level.
    """
    level = len(heading) - len(heading.lstrip("#"))
    _, found, rest = text.partition(f"\n{heading}\n")
    expect(found, f"no heading {heading!r}")
    return re.split(rf"^#{{1,{level}}} ", rest, maxsplit=1, flags=re.MULTILINE)[0]


def _flat(text: str) -> str:
    return " ".join(text.split())


def _kinds() -> list[str]:
    section = _section(LABELS.read_text(encoding="utf-8"), "## Kind")
    return [match["kind"] for match in _KIND_ROW.finditer(section)]


def test_silent_failure_shapes_follow_the_empty_catch_item() -> None:
    section = _section(
        QA.read_text(encoding="utf-8"), "### 3. Error Handling (For CODE PRs - CRITICAL)"
    )
    items = [line for line in section.splitlines() if line.startswith("- [ ]")]
    start = next(i for i, item in enumerate(items) if "empty catch blocks" in item)
    shapes = items[start + 1 : start + 4]
    expect_in("soft-delete filter", shapes[0])
    expect_in("changed upstream contract", shapes[1])
    expect_in("transaction", shapes[2])


def test_guard_break_procedure() -> None:
    text = _flat(_section(QA.read_text(encoding="utf-8"), "## Analysis Focus Areas"))
    start = text.index("**Break each new guard**")
    procedure = text[start : text.index("Never predict its result.", start)]
    for rule in (
        "in every review, standard or deep",
        "Unless you know the user wrote the code and the guard stops no delete, write, send, or",
        "command, the shell must have no credentials, network, or writes outside the copy.",
        "without `.git`, to a new temporary folder. Never edit the reviewed tree",
        "zero or two matches are not evidence",
        "must now fail. Restore the file",
        "cannot run as required, or hangs",
        "under `Not run` with the reason",
    ):
        expect_in(rule, procedure)


def test_each_silent_failure_shape_blocks_the_merge() -> None:
    section = _section(QA.read_text(encoding="utf-8"), "### CRITICAL_FAIL (Merge Blocked)")
    for condition in ("masked contract change", "lost transaction", "Deleted rows resurface"):
        row = re.search(rf"^\| [^|]*{condition} \| [^|]+ \|$", section, re.MULTILINE)
        expect(row, condition)


def test_a_new_guard_selects_the_qa_axis() -> None:
    text = _flat(AXIS_SELECTION.read_text(encoding="utf-8"))
    expect_in("Declare `error-handling` also for a new guard", text)
    expect_in("| `error-handling` | `reliability`, `qa` |", text)


def test_no_rule_tells_the_reviewer_to_hide_an_unrun_test() -> None:
    text = QA.read_text(encoding="utf-8")
    expect_not_in("Do NOT claim you cannot run tests", text)
    evidence = _section(text, "## Evidence Requirements")
    expect_in("- Guard breaks:", evidence)
    expect_in("- Not run:", evidence)


def test_performance_names_four_shapes() -> None:
    section = _section(CODE_QUALITY.read_text(encoding="utf-8"), "### 7. Performance of the Diff")
    shapes = re.findall(r"^- \*\*([^*]+)\*\*:", section, re.MULTILINE)
    expect_equal(
        shapes,
        [
            "Query per row (N+1)",
            "Redundant work",
            "Wasteful allocation",
            "Blocking call",
        ],
    )


def test_workaround_comment_is_a_finding_and_an_invariant_is_exempt() -> None:
    section = _section(CODE_QUALITY.read_text(encoding="utf-8"), "### 8. Comments")
    workaround, exempt = (line for line in section.splitlines() if line.startswith("- **"))
    expect(workaround.startswith("- **Workaround comment**"), workaround)
    expect_in("`high` finding", workaround)
    expect(exempt.startswith("- **Exempt**"), exempt)
    expect_in("invariant holds", exempt)
    expect_in("outside product, with its tracking link", exempt)


@pytest.mark.parametrize(
    "rule",
    [
        REVIEW.parent / "build" / "references" / "rule-code-quality.md",
        ROOT / ".agents" / "governance" / "code-quality.md",
    ],
    ids=["build rule", "governance"],
)
def test_no_standard_asks_for_a_comment_that_review_rejects(rule: Path) -> None:
    text = _flat(rule.read_text(encoding="utf-8"))
    expect_in("a workaround for a vendor bug with its tracking link or removal version", text)


def test_json_enum_can_carry_the_new_categories() -> None:
    text = CODE_QUALITY.read_text(encoding="utf-8")
    match = re.search(r'"category": "([a-z|-]+)"', text)
    categories = match[1].split("|") if match else []
    expect_equal({"performance", "comments"} - set(categories), set())


def test_kinds_are_short_unique_and_lower_case() -> None:
    kinds = _kinds()
    expect(kinds, "the kind table has no rows")
    expect_equal(len(kinds), len(set(kinds)))
    for kind in kinds:
        expect_equal(kind, kind.lower())
        expect(len(kind.split()) in range(2, 5), kind)


@pytest.mark.parametrize(
    "kind",
    [
        "swallowed error",
        "unscoped query",
        "workaround comment",
        "query per row",
        "redundant work",
        "wasteful allocation",
        "blocking call",
        "missing soft-delete filter",
        "masked contract change",
        "lost transaction",
        "unpinned guard",
    ],
)
def test_each_named_check_has_a_kind(kind: str) -> None:
    expect(kind in _kinds(), kind)


def test_a_new_kind_is_listed_and_the_marker_is_not_its_source() -> None:
    section = _section(LABELS.read_text(encoding="utf-8"), "## Kind")
    expect_in("print `New kind: <kind>: <the mistake>`", section)
    expect_in("The marker commit holds verdicts, not kinds.", section)


def test_who_needs_a_kind_and_when_it_repeats() -> None:
    section = _section(LABELS.read_text(encoding="utf-8"), "## Kind")
    expect_in("Every CRITICAL and IMPORTANT finding carries a **kind**", section)
    expect_in("The same mistake gets the same words every time", section)


def test_output_asks_for_a_kind_and_ends_with_not_run() -> None:
    output = _section(TEMPLATE.read_text(encoding="utf-8"), "## Output")
    paragraphs = [part for part in output.strip().split("\n\n") if part.strip()]
    expect_in("- **kind**:", output)
    expect_in("resources/finding-severity.md", output)
    expect(paragraphs[-1].startswith("End every report with **Not run**"), paragraphs[-1])
    expect_in("**Not run**", output.partition("**FINAL VERDICT**")[2])


@pytest.mark.parametrize("verdict", ["PASS", "WARN", "CRITICAL_FAIL", "UNKNOWN"])
def test_the_section_does_not_change_the_parsed_verdict(verdict: str) -> None:
    section = _section(LABELS.read_text(encoding="utf-8"), "## Not run")
    (shape,) = re.findall(r"```text\n(.*?)```", section, re.DOTALL)
    head, bullet = shape.splitlines()
    reasons = {
        "security": "UNKNOWN, the axis crashed",
        "qa verdict": "PASS",
        "final verdict": "CRITICAL_FAIL not computed",
    }
    lines = [
        bullet.replace("<check>", check).replace("<reason>", reason)
        for check, reason in reasons.items()
    ]
    expect("- qa verdict: PASS" in lines, f"{lines}")
    report = f"Verdict: {verdict}\n"
    tail = "\n".join([head, *lines])
    expect_equal(extract_verdict(report), verdict)
    expect_equal(extract_verdict(f"{report}\n{tail}\n"), verdict)


def test_an_unrun_check_is_never_a_pass() -> None:
    section = _section(LABELS.read_text(encoding="utf-8"), "## Not run")
    expect_in("Never write that a check passed, or was clean, when it did not run.", section)


def test_pre_push_gate_uses_the_same_section() -> None:
    text = PR_QUALITY.read_text(encoding="utf-8")
    expect_in("If both are empty, emit PASS with the **Not run** section", _flat(text))
    output = _flat(_section(text, "## Output"))
    expect_in("End every run, with one axis or six, with the **Not run** section", output)
    expect_in("`finding-severity.md`, next to this file, defines it", output)
    expect_in("End every run", output.partition("**Next Steps**")[2])
    expect_in("Not run section", _section(text, "## Verification"))


@pytest.mark.parametrize(
    "path", [QA, CODE_QUALITY, LABELS, PR_QUALITY, AXIS_SELECTION], ids=lambda p: p.name
)
def test_mirrors_match_and_hold_no_unicode_dash(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    expect_not_in("\u2014", source)
    expect_not_in("\u2013", source)
    copies = [mirror / path.relative_to(REVIEW) for mirror in MIRRORS]
    for copy in copies:
        expect(copy.read_bytes() == path.read_bytes(), f"{copy} differs from its source")
