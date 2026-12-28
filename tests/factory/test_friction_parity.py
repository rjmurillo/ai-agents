"""The filing gate and the factory loop read one body the same way (issue 8231)."""

from __future__ import annotations

import ast
import importlib
import json
from operator import itemgetter
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from scripts.eval import eval_friction_parity as runner
from scripts.factory import loop_queue
from scripts.friction_judge.filing_gate import check_body
from tests.factory.factory_helpers import CONFIG, check_contains, check_equal, check_flag

if TYPE_CHECKING:
    from scripts.factory.loop_core import Json, JsonObject

ROOT = Path(__file__).resolve().parents[2]
CASES = cast("JsonObject", json.loads(runner.DEFAULT_CASES.read_text(encoding="utf-8")))
SCORED = [*cast("list[JsonObject]", CASES["bodies"]), *cast("list[JsonObject]", CASES["flows"])]
PASSED = {
    "control-measured",
    "control-unmeasured",
    "control-crlf",
    "control-commas",
    "case2-second-evidence-section",
    "case2-second-cost-section",
    "case3-indented-count",
    "case3-indented-cost",
    "case3-indented-unmeasured",
    "fence-heading",
}
# Fragments of a section heading regex and of the schema's number regexes.
PRIVATE_PATTERNS = ("^## ", "## (", r"\d[\d,]", r"\d{1,")
READERS = (
    "src/claude/skills/friction/scripts/validate_issue.py",
    "scripts/factory/loop_judge.py",
    "scripts/factory/loop_queue.py",
)


@pytest.mark.parametrize("case", SCORED, ids=itemgetter("id"))
def test_the_gate_and_the_factory_agree(case: JsonObject) -> None:
    empty: JsonObject = {"bodies": [], "flows": [], "known_open": []}
    kind = "flows" if "flow" in case else "bodies"
    scored, _ = runner.run({**empty, kind: [case]})
    check_equal([row for row in scored if not row.agree], [], "mismatches")


def test_the_corpus_covers_each_case_of_the_issue() -> None:
    groups = {case["group"] for case in SCORED}
    missing = [f"issue-case-{n}" for n in range(1, 6) if f"issue-case-{n}" not in groups]
    check_equal(missing, [], "issue cases without a parity case")


def test_the_gate_and_the_blueprint_name_the_same_units() -> None:
    schema = importlib.import_module("src.claude.skills.friction.scripts.friction_schema")
    check_equal(schema.COST_UNITS, set(CONFIG["judge_format"]["cost_units"]), "cost units")


def test_the_gate_passes_the_bodies_it_should() -> None:
    # The eval scores agreement. A parser that reads nothing would agree on every body, so
    # the verdict of each body is pinned here.
    bodies = cast("list[JsonObject]", CASES["bodies"])
    passed = {cast("str", c["id"]) for c in bodies if check_body(cast("str", c["body"])).valid}
    check_equal(passed, PASSED, "bodies the gate passes")


@pytest.mark.parametrize("path", READERS)
def test_each_reader_imports_the_one_parser(path: str) -> None:
    tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    names = [
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    ]
    check_flag("friction_schema" in names, path, expected=True)


@pytest.mark.parametrize("path", READERS[:2])
def test_no_schema_reader_keeps_its_own_section_or_number_regex(path: str) -> None:
    # loop_queue.py keeps number patterns for prose issues, which are not schema v1.
    tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    texts = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]
    found = [text for text in texts if any(part in text for part in PRIVATE_PATTERNS)]
    check_equal(found, [], "private regexes")


def _judge_body(evidence: str, cost: str = "- 4 failed_requests (w)") -> str:
    return f"## Measured cost\n\n{cost}\n\n## Evidence\n\n{evidence}\n"


@pytest.mark.parametrize(
    ("evidence", "expected"),
    [
        ("- sessions: 5 (w)\n- sessions: 5 (w)", 5),
        ("- sessions: 5,000 (w)\n- sessions: 5000 (w)", 5000),
        ("- failed_runs: 7 (w)\n  - failed_runs: 3 on main", 7),
        ("- failed_runs: (see log)\n- sessions: 5 (w)", 5),
    ],
)
def test_a_body_older_than_schema_v1_keeps_its_count(evidence: str, expected: int) -> None:
    finding = loop_queue.parse_finding(_judge_body(evidence), CONFIG["judge_format"])
    check_equal(finding.failed_runs, expected, "failed_runs")


def test_nested_cost_details_are_not_added_to_their_parent() -> None:
    cost = "- 100 failed_requests (w)\n  - 60 failed_requests (a)\n  - 40 failed_requests (b)"
    body = _judge_body("- failed_runs: 7 (w)", cost)
    check_equal(loop_queue.parse_finding(body, CONFIG["judge_format"]).cost, {"retries": 100.0})


def test_the_class_is_not_read_from_a_fenced_example() -> None:
    example = "```\nFriction class: `example`. Source: `x`.\n```\nFriction class: `real`.\n\n"
    body = example + _judge_body("- failed_runs: 7 (w)")
    finding = loop_queue.parse_finding(body, CONFIG["judge_format"])
    check_equal(finding.friction_class, "real", "class")


def test_a_repeated_count_key_is_not_read() -> None:
    body = "## Measured cost\n\n- 4 failed_requests (w)\n\n## Evidence\n\n"
    finding = loop_queue.parse_finding(
        body + "- failed_runs: 7 (w)\n- failed_runs: 40 (w)\n", CONFIG["judge_format"]
    )
    check_equal(finding.failed_runs, None, "failed_runs")
    check_contains(
        "\n".join(finding.problems), "failed_runs: 2 lines with different values, keep one"
    )


def test_a_fenced_block_in_the_root_cause_stays_in_the_text() -> None:
    body = (
        "## Measured cost\n\n- 4 failed_requests (w)\n\n## Evidence\n\n- failed_runs: 7 (w)\n\n"
        "## Suspected root cause\n\nThe log says:\n\n```\n## boom\n```\n"
    )
    cause = loop_queue.parse_finding(body, CONFIG["judge_format"]).suspected_root_cause
    check_equal(cause, "The log says:\n\n```\n## boom\n```", "cause")


def test_a_mismatch_exits_one_and_names_the_case(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # A body that states other counts than the factory reads must turn the eval red.
    intended: JsonObject = {"failed_runs": 1, "total_runs": 1, "cost": {}}
    cases: dict[str, Json] = {
        "bodies": [{**SCORED[0], "intended": intended}],
        "flows": [],
        "known_open": [],
    }
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(cases), encoding="utf-8")
    check_equal(runner.main(["--cases", str(path)]), runner.EXIT_MISMATCH, "exit code")
    out = capsys.readouterr().out
    check_contains(out, "MISMATCH   control-measured")
    check_contains(out, "mismatches: 1 of 1")


def test_the_committed_cases_exit_zero(capsys: pytest.CaptureFixture[str]) -> None:
    check_equal(runner.main([]), runner.EXIT_OK, "exit code")
    check_contains(capsys.readouterr().out, "mismatches: 0 of 23")


def test_a_label_case_that_files_nothing_is_a_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    file_issue = importlib.import_module("src.claude.skills.friction.scripts.file_issue")
    monkeypatch.setattr(file_issue, "main", lambda *_args, **_kwargs: 2)
    flows: list[Json] = [c for c in SCORED if c.get("flow") == "label_failure"]
    scored, _ = runner.run({"bodies": [], "flows": flows, "known_open": []})
    check_equal([verdict.agree for verdict in scored], [False], "verdicts")


def test_an_unreadable_cases_file_exits_two(tmp_path: Path) -> None:
    check_equal(runner.main(["--cases", str(tmp_path / "none.json")]), runner.EXIT_CONFIG, "exit")
