"""Tests for check_design_review_gate.py."""

from __future__ import annotations

import importlib.util
import io
import re
import sys
from pathlib import Path

import pytest
import yaml

_SCRIPTS_DIR = Path(__file__).resolve().parents[1] / ".github" / "scripts"


def _import_script(name: str):
    spec = importlib.util.spec_from_file_location(name, _SCRIPTS_DIR / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_mod = _import_script("check_design_review_gate")
extract_verdict = _mod.extract_verdict
check_review_file = _mod.check_review_file
run_gate = _mod.run_gate
main = _mod.main
parse_yaml_frontmatter = _mod.parse_yaml_frontmatter
BLOCKING_VERDICTS = _mod.BLOCKING_VERDICTS
PASSING_VERDICTS = _mod.PASSING_VERDICTS
BLOCKING_PRIORITIES = _mod.BLOCKING_PRIORITIES
ADVISORY_VERDICTS = _mod.ADVISORY_VERDICTS


def _review(status: str, priority: str = "P1") -> str:
    return f"---\nstatus: {status}\npriority: {priority}\n---\n# Review\n"


# ---------------------------------------------------------------------------
# parse_yaml_frontmatter
# ---------------------------------------------------------------------------


class TestParseYamlFrontmatter:
    def test_valid_frontmatter(self):
        content = "---\nstatus: complete\nreviewer: architect\n---\n# Title"
        result = parse_yaml_frontmatter(content)
        assert result["status"] == "complete"
        assert result["reviewer"] == "architect"

    def test_no_frontmatter(self):
        content = "# Title\n\nSome content"
        assert parse_yaml_frontmatter(content) == {}

    def test_frontmatter_not_at_start(self):
        content = "\n---\nstatus: complete\n---"
        assert parse_yaml_frontmatter(content) == {}


# ---------------------------------------------------------------------------
# extract_verdict
# ---------------------------------------------------------------------------


class TestExtractVerdict:
    def test_yaml_frontmatter_status(self):
        content = "---\nstatus: complete\n---\n# Review"
        assert extract_verdict(content) == "COMPLETE"

    def test_markdown_verdict_with_brackets(self):
        content = "# Review\n\n**Verdict**: [PASS] - Good work"
        assert extract_verdict(content) == "PASS"

    def test_markdown_verdict_without_brackets(self):
        content = "# Review\n\n**Verdict**: NEEDS_CHANGES"
        assert extract_verdict(content) == "NEEDS_CHANGES"

    def test_markdown_status_field(self):
        content = "# Review\n\n**Status**: APPROVED with recommendations"
        assert extract_verdict(content) == "APPROVED"

    def test_uppercase_verdict(self):
        content = "# Review\n\n**VERDICT**: PASS"
        assert extract_verdict(content) == "PASS"

    def test_verdict_concerns(self):
        content = "**Verdict**: CONCERNS (P0: 1, P1: 8)"
        assert extract_verdict(content) == "CONCERNS"

    def test_verdict_needs_adr(self):
        content = "**Verdict**: NEEDS_ADR (with conditional APPROVE)"
        assert extract_verdict(content) == "NEEDS_ADR"

    def test_no_verdict_found(self):
        content = "# Review\n\nNo verdict here."
        assert extract_verdict(content) == ""

    def test_status_with_bracket_format(self):
        content = "**Status**: [PASS]"
        assert extract_verdict(content) == "PASS"

    def test_status_warning_bracket(self):
        content = "**Status**: [WARNING] - Conditional approval"
        assert extract_verdict(content) == "WARNING"


# ---------------------------------------------------------------------------
# check_review_file
# ---------------------------------------------------------------------------


class TestCheckReviewFile:
    def test_blocking_verdict(self, tmp_path):
        review = tmp_path / "DESIGN-REVIEW-test.md"
        review.write_text(_review("NEEDS_CHANGES"))
        result = check_review_file(str(review))
        assert result.is_blocking is True
        assert result.verdict == "NEEDS_CHANGES"

    def test_passing_verdict(self, tmp_path):
        review = tmp_path / "DESIGN-REVIEW-test.md"
        review.write_text("# Review\n\n**Verdict**: [PASS]\n")
        result = check_review_file(str(review))
        assert result.is_blocking is False
        assert result.verdict == "PASS"

    @pytest.mark.parametrize("verdict", ["NEEDS_CHANGES", "BLOCKED", "FAIL", "REJECTED"])
    def test_a_review_without_frontmatter_is_advisory(self, verdict, tmp_path):
        """ADR-051 step 0: without frontmatter there is no priority to block at."""
        review = tmp_path / "DESIGN-REVIEW-test.md"
        review.write_text(f"# Review\n\n**Verdict**: {verdict}\n")
        result = check_review_file(str(review))
        assert (result.verdict, result.priority) == (verdict, "")
        assert result.is_blocking is False
        assert result.is_advisory is True


# ---------------------------------------------------------------------------
# run_gate
# ---------------------------------------------------------------------------


class TestRunGate:
    def _setup_reviews(self, tmp_path, reviews: dict[str, str]) -> str:
        """Create design review files in a temp directory structure."""
        arch_dir = tmp_path / ".project-toolkit" / "architecture"
        arch_dir.mkdir(parents=True)
        for name, content in reviews.items():
            (arch_dir / f"DESIGN-REVIEW-{name}.md").write_text(content)
        return str(tmp_path)

    def test_no_review_files_passes(self, tmp_path):
        arch_dir = tmp_path / ".project-toolkit" / "architecture"
        arch_dir.mkdir(parents=True)
        output = io.StringIO()
        rc = run_gate(str(tmp_path), output=output)
        assert rc == 0
        assert "No design review files found" in output.getvalue()

    def test_all_passing_reviews(self, tmp_path):
        base = self._setup_reviews(
            tmp_path,
            {
                "alpha": "**Verdict**: [PASS]\n",
                "beta": "**Status**: APPROVED\n",
            },
        )
        output = io.StringIO()
        rc = run_gate(base, output=output)
        assert rc == 0
        assert "All design reviews pass" in output.getvalue()

    def test_one_blocking_review_fails(self, tmp_path):
        base = self._setup_reviews(
            tmp_path,
            {
                "alpha": "**Verdict**: [PASS]\n",
                "beta": _review("NEEDS_CHANGES"),
            },
        )
        output = io.StringIO()
        rc = run_gate(base, output=output)
        assert rc == 1
        assert "1 blocking review(s) found" in output.getvalue()

    def test_multiple_blocking_reviews(self, tmp_path):
        base = self._setup_reviews(
            tmp_path,
            {
                "alpha": _review("NEEDS_CHANGES", "P0"),
                "beta": _review("BLOCKED"),
                "gamma": "**Verdict**: [PASS]\n",
            },
        )
        output = io.StringIO()
        rc = run_gate(base, output=output)
        assert rc == 1
        assert "2 blocking review(s) found" in output.getvalue()

    def test_concerns_verdict_passes(self, tmp_path):
        base = self._setup_reviews(
            tmp_path,
            {
                "alpha": "**Verdict**: CONCERNS\n",
            },
        )
        output = io.StringIO()
        rc = run_gate(base, output=output)
        assert rc == 0

    def test_yaml_frontmatter_blocking(self, tmp_path):
        base = self._setup_reviews(
            tmp_path,
            {
                "alpha": _review("NEEDS_CHANGES"),
            },
        )
        output = io.StringIO()
        rc = run_gate(base, output=output)
        assert rc == 1

    def test_an_advisory_review_is_reported_and_passes(self, tmp_path, monkeypatch):
        output_file = tmp_path / "github_output"
        output_file.touch()
        monkeypatch.setenv("GITHUB_OUTPUT", str(output_file))
        base = self._setup_reviews(
            tmp_path, {"alpha": _review("NEEDS_CHANGES", "P2"), "beta": _review("APPROVED")}
        )
        output = io.StringIO()
        assert run_gate(base, output=output) == 0
        text = output.getvalue()
        assert "[ADVISORY] .project-toolkit/architecture/DESIGN-REVIEW-alpha.md" in text
        assert "Does not block (priority: P2)" in text
        assert "No review blocks. 1 advisory review(s) ask for changes." in text
        assert "All design reviews pass" not in text
        assert "gate_result=PASS" in output_file.read_text()
        assert "blocking_count=0" in output_file.read_text()

    def test_an_advisory_review_does_not_hide_a_blocking_one(self, tmp_path):
        base = self._setup_reviews(
            tmp_path, {"alpha": _review("NEEDS_CHANGES", "P2"), "beta": _review("BLOCKED", "P0")}
        )
        output = io.StringIO()
        assert run_gate(base, output=output) == 1
        assert "1 blocking review(s) found" in output.getvalue()
        assert "DESIGN-REVIEW-beta.md (BLOCKED)" in output.getvalue()

    def test_yaml_frontmatter_passing(self, tmp_path):
        base = self._setup_reviews(
            tmp_path,
            {
                "alpha": "---\nstatus: complete\n---\n# Review\n",
            },
        )
        output = io.StringIO()
        rc = run_gate(base, output=output)
        assert rc == 0

    def test_github_output_written(self, tmp_path, monkeypatch):
        output_file = tmp_path / "github_output"
        output_file.touch()
        monkeypatch.setenv("GITHUB_OUTPUT", str(output_file))

        base = self._setup_reviews(
            tmp_path,
            {
                "alpha": _review("NEEDS_CHANGES"),
            },
        )
        run_gate(base, output=io.StringIO())

        outputs = output_file.read_text()
        assert "gate_result=FAIL" in outputs
        assert "blocking_count=1" in outputs


# ---------------------------------------------------------------------------
# Tests: main - exit contract
# ---------------------------------------------------------------------------


class TestMainExitContract:
    def test_blocking_review_exits_nonzero(self, tmp_path):
        """Existing TestRunGate cases assert on run_gate()'s return value, a
        helper one layer below the CLI. That proves the helper detects a
        blocking review; it proves nothing about the process exit code
        (issue #4528). This drives main() itself.
        """
        arch_dir = tmp_path / ".project-toolkit" / "architecture"
        arch_dir.mkdir(parents=True)
        (arch_dir / "DESIGN-REVIEW-beta.md").write_text(_review("NEEDS_CHANGES"))

        rc = main(["--base-dir", str(tmp_path)])

        assert rc != 0


# ---------------------------------------------------------------------------
# Blocking verdict set completeness
# ---------------------------------------------------------------------------


class TestVerdictSets:
    """The gate decides as ADR-051, "CI Gate Logic", says."""

    def test_the_sets_are_those_of_the_adr(self):
        assert BLOCKING_VERDICTS == {"NEEDS_CHANGES", "BLOCKED"}
        assert BLOCKING_PRIORITIES == {"P0", "P1"}

    def test_the_verdict_sets_are_disjoint(self):
        assert BLOCKING_VERDICTS.isdisjoint(PASSING_VERDICTS | ADVISORY_VERDICTS)
        assert ADVISORY_VERDICTS.isdisjoint(PASSING_VERDICTS)

    @pytest.mark.parametrize(
        "verdict", sorted(BLOCKING_VERDICTS | ADVISORY_VERDICTS | PASSING_VERDICTS)
    )
    @pytest.mark.parametrize("priority", ["P0", "P1", "P2", "", "High"])
    def test_only_a_blocking_verdict_at_p0_or_p1_blocks(self, verdict, priority, tmp_path):
        review = tmp_path / "review.md"
        review.write_text(_review(verdict, priority))
        result = check_review_file(str(review))
        blocks = verdict in {"NEEDS_CHANGES", "BLOCKED"} and priority in {"P0", "P1"}
        assert result.is_blocking is blocks
        asks = verdict in {"NEEDS_CHANGES", "BLOCKED", "FAIL", "REJECTED"}
        assert result.is_advisory is (asks and not blocks)

    @pytest.mark.parametrize("priority", ['"P1"', "'P0'", "p1", "P1  # P0 | P1 | P2", '" P0 "'])
    def test_a_plain_or_quoted_blocking_priority_blocks(self, priority, tmp_path):
        review = tmp_path / "review.md"
        review.write_text(_review("NEEDS_CHANGES", priority))
        assert check_review_file(str(review)).is_blocking is True


_UNREADABLE = {
    "double-quoted-key": '"priority": P1',
    "single-quoted-key": "'priority': P1",
    "escaped-key": '"\\x70riority": P1',
    "explicit-key": "? priority\n: P1",
    "next-line": "priority:\n  P1",
    "next-line-after-a-comment": "priority: # note\n  P1",
    "folded": "priority: >-\n  P1",
    "literal": "priority: |\n  P1",
    "tag": "priority: !!str P1",
    "anchor": "priority: &p P1",
    "alias": "level: &p P1\npriority: *p",
    "merge-key": "base: &b\n  priority: P1\n<<: *b",
    "escaped-value": 'priority: "\\x50\\x31"',
    "line-in-a-quoted-scalar": 'priority: P1\nscope: "x\n\npriority: P2"',
    "repeated-key": "priority: P2\npriority: P1",
}

_HIDDEN_STATUS = {
    "indented-block": "  status: BLOCKED\n  priority: P0",
    "quoted-key": '"status": BLOCKED\npriority: P0',
    "next-line": "status:\n  BLOCKED\npriority: P0",
    "flow-mapping": "{status: BLOCKED, priority: P0}",
    "explicit-key": "? status\n: BLOCKED\npriority: P0",
    "quoted-key-after-a-plain-one": 'status: REJECTED\n"status": BLOCKED\npriority: P0',
}


class TestFieldsTheGateCannotRead:
    """Valid YAML that the flat reader misreads must not let a P1 review pass."""

    @pytest.mark.parametrize("lines", _UNREADABLE.values(), ids=_UNREADABLE)
    @pytest.mark.parametrize("verdict", sorted(BLOCKING_VERDICTS))
    def test_it_blocks_and_says_how_to_write_it(self, verdict, lines, tmp_path):
        text = f"status: {verdict}\n{lines}\n"
        loaded = str(yaml.safe_load(text)["priority"]).strip()
        assert loaded == "P1", "the case must be P1 for a real YAML parser"
        arch_dir = tmp_path / ".project-toolkit" / "architecture"
        arch_dir.mkdir(parents=True)
        (arch_dir / "DESIGN-REVIEW-a.md").write_text(f"---\n{text}---\n# Review\n")
        output = io.StringIO()
        assert run_gate(str(tmp_path), output=output) == 1
        text = output.getvalue()
        assert re.search(r"The gate cannot read the (status or the )?priority\.", text)
        assert "Write each on one plain line, such as priority: P1." in text

    @pytest.mark.parametrize("lines", _UNREADABLE.values(), ids=_UNREADABLE)
    def test_it_does_not_block_an_approved_review(self, lines, tmp_path):
        review = tmp_path / "review.md"
        review.write_text(f"---\nstatus: APPROVED\n{lines}\n---\n# Review\n")
        result = check_review_file(str(review))
        assert (result.is_blocking, result.is_advisory) == (False, False)

    @pytest.mark.parametrize("lines", _HIDDEN_STATUS.values(), ids=_HIDDEN_STATUS)
    @pytest.mark.parametrize("body", sorted(BLOCKING_VERDICTS | ADVISORY_VERDICTS))
    def test_a_body_verdict_does_not_hide_a_blocking_frontmatter(self, body, lines, tmp_path):
        loaded = yaml.safe_load(lines)
        assert (loaded["status"], loaded["priority"]) == ("BLOCKED", "P0")
        review = tmp_path / "review.md"
        review.write_text(f"---\n{lines}\n---\n# Review\n\n**Verdict**: {body}\n")
        result = check_review_file(str(review))
        assert result.is_blocking is True
        assert "status" in result.unreadable

    def test_an_unreadable_priority_of_an_advisory_verdict_is_not_called_unset(self, tmp_path):
        arch_dir = tmp_path / ".project-toolkit" / "architecture"
        arch_dir.mkdir(parents=True)
        text = "---\nstatus: REJECTED\npriority: !!str P0\n---\n"
        (arch_dir / "DESIGN-REVIEW-a.md").write_text(text)
        output = io.StringIO()
        assert run_gate(str(tmp_path), output=output) == 0
        assert "Does not block (priority: cannot be read)." in output.getvalue()

    @pytest.mark.parametrize("before", ["", "\n", "# note\n"])
    @pytest.mark.parametrize("indent", ["  ", " "])
    @pytest.mark.parametrize("verdict", sorted(BLOCKING_VERDICTS))
    def test_an_indented_block_with_a_body_verdict_blocks(self, verdict, indent, before, tmp_path):
        text = f"{before}{indent}status: {verdict}\n{indent}priority: P0\n"
        assert yaml.safe_load(text)["priority"] == "P0"
        review = tmp_path / "review.md"
        review.write_text(f"---\n{text}---\n# Review\n\n**Verdict**: {verdict}\n")
        result = check_review_file(str(review))
        assert (result.priority, result.is_blocking) == (None, True)

    @pytest.mark.parametrize(
        ("lines", "priority"),
        [
            ("scope: x", ""),
            ("priority:\nscope: x", ""),
            ('priority: ""', ""),
            ("priority: P2  # P0 | P1", "P2"),
            ("# priority: P1\npriority: P2", "P2"),
            ("issues:\n  - priority: P1\n- x: y\npriority: P2", "P2"),
            ("scope: |\n  priority: P1\npriority: P2", "P2"),
        ],
    )
    def test_a_readable_or_absent_priority_stays_advisory(self, lines, priority, tmp_path):
        review = tmp_path / "review.md"
        review.write_text(f"---\nstatus: NEEDS_CHANGES\n{lines}\n---\n# Review\n")
        result = check_review_file(str(review))
        assert (result.priority, result.is_advisory) == (priority, True)
