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
    """Return the body under *heading*, up to the next heading of the same or a higher level."""
    level = len(heading) - len(heading.lstrip("#"))
    _, found, rest = text.partition(f"\n{heading}\n")
    assert found, f"no heading {heading!r}"
    return re.split(rf"^#{{1,{level}}} ", rest, maxsplit=1, flags=re.MULTILINE)[0]


def _flat(text: str) -> str:
    return " ".join(text.split())


def _kinds() -> list[str]:
    section = _section(LABELS.read_text(encoding="utf-8"), "## Kind")
    return [match["kind"] for match in _KIND_ROW.finditer(section)]


class TestQaAxis:
    def test_silent_failure_shapes_follow_the_empty_catch_item(self) -> None:
        section = _section(
            QA.read_text(encoding="utf-8"), "### 3. Error Handling (For CODE PRs - CRITICAL)"
        )
        items = [line for line in section.splitlines() if line.startswith("- [ ]")]
        start = next(i for i, item in enumerate(items) if "empty catch blocks" in item)
        shapes = items[start + 1 : start + 4]
        assert "soft-delete filter" in shapes[0]
        assert "changed upstream contract" in shapes[1]
        assert "transaction" in shapes[2]

    def test_guard_break_procedure(self) -> None:
        text = _flat(_section(QA.read_text(encoding="utf-8"), "## Analysis Focus Areas"))
        start = text.index("**Break each new guard**")
        procedure = text[start : text.index("Never predict its result.", start)]
        for rule in (
            "in every review, standard or deep",
            "Unless you know the user wrote the code and the guard stops no delete, write, send, "
            "or command, the shell must have no credentials, network, or writes outside the copy.",
            "without `.git`, to a new temporary folder. Never edit the reviewed tree",
            "zero or two matches are not evidence",
            "must now fail. Restore the file",
            "cannot run as required, or hangs",
            "under `Not run` with the reason",
        ):
            assert rule in procedure

    def test_each_silent_failure_shape_blocks_the_merge(self) -> None:
        section = _section(QA.read_text(encoding="utf-8"), "### CRITICAL_FAIL (Merge Blocked)")
        for condition in ("masked contract change", "lost transaction", "Deleted rows resurface"):
            assert re.search(rf"^\| [^|]*{condition} \| [^|]+ \|$", section, re.MULTILINE), (
                condition
            )

    def test_a_new_guard_selects_the_qa_axis(self) -> None:
        text = _flat(AXIS_SELECTION.read_text(encoding="utf-8"))
        assert "Declare `error-handling` also for a new guard" in text
        assert "| `error-handling` | `reliability`, `qa` |" in text

    def test_no_rule_tells_the_reviewer_to_hide_an_unrun_test(self) -> None:
        text = QA.read_text(encoding="utf-8")
        assert "Do NOT claim you cannot run tests" not in text
        evidence = _section(text, "## Evidence Requirements")
        assert "- Guard breaks:" in evidence
        assert "- Not run:" in evidence


class TestCodeQualityAxis:
    def test_performance_names_four_shapes(self) -> None:
        section = _section(
            CODE_QUALITY.read_text(encoding="utf-8"), "### 7. Performance of the Diff"
        )
        shapes = re.findall(r"^- \*\*([^*]+)\*\*:", section, re.MULTILINE)
        assert shapes == [
            "Query per row (N+1)",
            "Redundant work",
            "Wasteful allocation",
            "Blocking call",
        ]

    def test_workaround_comment_is_a_finding_and_an_invariant_is_exempt(self) -> None:
        section = _section(CODE_QUALITY.read_text(encoding="utf-8"), "### 8. Comments")
        workaround, exempt = (line for line in section.splitlines() if line.startswith("- **"))
        assert workaround.startswith("- **Workaround comment**")
        assert "`high` finding" in workaround
        assert exempt.startswith("- **Exempt**")
        assert "invariant holds" in exempt
        assert "outside product, with its tracking link" in exempt

    @pytest.mark.parametrize(
        "rule",
        [
            REVIEW.parent / "build" / "references" / "rule-code-quality.md",
            ROOT / ".agents" / "governance" / "code-quality.md",
        ],
        ids=["build rule", "governance"],
    )
    def test_no_standard_asks_for_a_comment_that_review_rejects(self, rule: Path) -> None:
        text = _flat(rule.read_text(encoding="utf-8"))
        assert "a workaround for a vendor bug with its tracking link or removal version" in text

    def test_json_enum_can_carry_the_new_categories(self) -> None:
        text = CODE_QUALITY.read_text(encoding="utf-8")
        match = re.search(r'"category": "([a-z|-]+)"', text)
        assert match
        assert {"performance", "comments"} <= set(match[1].split("|"))


class TestKinds:
    def test_kinds_are_short_unique_and_lower_case(self) -> None:
        kinds = _kinds()
        assert len(kinds) == len(set(kinds)) > 0
        for kind in kinds:
            assert kind == kind.lower()
            assert 2 <= len(kind.split()) <= 4, kind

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
    def test_each_named_check_has_a_kind(self, kind: str) -> None:
        assert kind in _kinds()

    def test_a_new_kind_is_listed_and_the_marker_is_not_its_source(self) -> None:
        section = _section(LABELS.read_text(encoding="utf-8"), "## Kind")
        assert "print `New kind: <kind>: <the mistake>`" in section
        assert "The marker commit holds verdicts, not kinds." in section

    def test_who_needs_a_kind_and_when_it_repeats(self) -> None:
        section = _section(LABELS.read_text(encoding="utf-8"), "## Kind")
        assert "Every CRITICAL and IMPORTANT finding carries a **kind**" in section
        assert "The same mistake gets the same words every time" in section


class TestReport:
    def test_output_asks_for_a_kind_and_ends_with_not_run(self) -> None:
        output = _section(TEMPLATE.read_text(encoding="utf-8"), "## Output")
        paragraphs = [part for part in output.strip().split("\n\n") if part.strip()]
        assert "- **kind**:" in output
        assert "resources/finding-severity.md" in output
        assert paragraphs[-1].startswith("End every report with **Not run**")
        assert output.index("**FINAL VERDICT**") < output.index("**Not run**")

    @pytest.mark.parametrize("verdict", ["PASS", "WARN", "CRITICAL_FAIL", "UNKNOWN"])
    def test_the_section_does_not_change_the_parsed_verdict(self, verdict: str) -> None:
        section = _section(LABELS.read_text(encoding="utf-8"), "## Not run")
        shape = re.search(r"```text\n(.*?)```", section, re.DOTALL)
        assert shape
        head, bullet = shape[1].splitlines()
        reasons = {
            "security": "UNKNOWN, the axis crashed",
            "qa verdict": "PASS",
            "final verdict": "CRITICAL_FAIL not computed",
        }
        lines = [
            bullet.replace("<check>", check).replace("<reason>", reason)
            for check, reason in reasons.items()
        ]
        assert "- qa verdict: PASS" in lines
        report = f"Verdict: {verdict}\n"
        tail = "\n".join([head, *lines])
        assert extract_verdict(f"{report}\n{tail}\n") == extract_verdict(report) == verdict

    def test_an_unrun_check_is_never_a_pass(self) -> None:
        section = _section(LABELS.read_text(encoding="utf-8"), "## Not run")
        assert "Never write that a check passed, or was clean, when it did not run." in section

    def test_pre_push_gate_uses_the_same_section(self) -> None:
        text = PR_QUALITY.read_text(encoding="utf-8")
        assert "If both are empty, emit PASS with the **Not run** section" in _flat(text)
        output = _flat(_section(text, "## Output"))
        assert "End every run, with one axis or six, with the **Not run** section" in output
        assert "resources/finding-severity.md" in output
        assert output.index("**Next Steps**") < output.index("End every run")
        assert "Not run section" in _section(text, "## Verification")


@pytest.mark.parametrize(
    "path", [QA, CODE_QUALITY, LABELS, PR_QUALITY, AXIS_SELECTION], ids=lambda p: p.name
)
def test_mirrors_match_and_hold_no_unicode_dash(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    assert "\u2014" not in source
    assert "\u2013" not in source
    copies = [mirror / path.relative_to(REVIEW) for mirror in MIRRORS]
    for copy in copies:
        assert copy.read_bytes() == path.read_bytes(), copy
