"""The filing gate and the factory loop read one body the same way (issue 8231)."""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from scripts.eval import eval_friction_parity as runner
from scripts.factory import loop_queue
from scripts.friction_judge.filing_gate import check_body
from tests.factory.factory_helpers import CONFIG, check_contains, check_equal, check_flag, issue

if TYPE_CHECKING:
    from scripts.factory.loop_core import Json, JsonObject

ROOT = Path(__file__).resolve().parents[2]
CASES = cast("JsonObject", json.loads(runner.DEFAULT_CASES.read_text(encoding="utf-8")))
LIVE = cast(
    "list[JsonObject]",
    json.loads((runner.DEFAULT_CASES.parent / "live-2026-12-24.json").read_text(encoding="utf-8")),
)
SCORED = [*cast("list[JsonObject]", CASES["bodies"]), *cast("list[JsonObject]", CASES["flows"])]
READERS = (
    "src/claude/skills/friction/scripts/validate_issue.py",
    "scripts/factory/loop_judge.py",
    "scripts/factory/loop_queue.py",
)


@pytest.mark.parametrize("case", SCORED, ids=lambda case: case["id"])
def test_the_gate_and_the_factory_agree(case: JsonObject) -> None:
    empty: JsonObject = {"bodies": [], "flows": [], "known_open": []}
    kind = "flows" if "flow" in case else "bodies"
    scored, _ = runner.run({**empty, kind: [case]})
    check_equal([row for row in scored if not row.agree], [], "mismatches")


def test_the_corpus_covers_each_case_of_the_issue() -> None:
    groups = {case["group"] for case in SCORED}
    missing = [f"issue-case-{n}" for n in range(1, 6) if f"issue-case-{n}" not in groups]
    check_equal(missing, [], "issue cases without a parity case")


@pytest.mark.parametrize("row", LIVE, ids=lambda row: str(row["number"]))
def test_a_live_body_still_passes_the_gate_and_reads_as_unmeasured(row: JsonObject) -> None:
    body = cast("str", row["body"])
    check_equal(check_body(body).errors, [], "gate errors")
    queue = loop_queue.build_queue([issue(1, body)], CONFIG)
    check_equal(cast("JsonObject", queue["counts"])["unmeasured"], 1, "unmeasured")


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


def test_a_repeated_count_key_is_not_read() -> None:
    body = "## Measured cost\n\n- 4 failed_requests (w)\n\n## Evidence\n\n"
    finding = loop_queue.parse_finding(
        body + "- failed_runs: 7 (w)\n- failed_runs: 40 (w)\n", CONFIG["judge_format"]
    )
    check_equal(finding.failed_runs, None, "failed_runs")
    check_contains("\n".join(finding.problems), "failed_runs: 2 lines, keep one")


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
    # The known-open unit case is a real mismatch, so scoring it must turn the eval red.
    cases: dict[str, Json] = {"bodies": CASES["known_open"], "flows": [], "known_open": []}
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(cases), encoding="utf-8")
    check_equal(runner.main(["--cases", str(path)]), runner.EXIT_MISMATCH, "exit code")
    out = capsys.readouterr().out
    check_contains(out, "MISMATCH   known-open-unit")
    check_contains(out, "mismatches: 1 of 1")


def test_the_committed_cases_exit_zero(capsys: pytest.CaptureFixture[str]) -> None:
    check_equal(runner.main([]), runner.EXIT_OK, "exit code")
    check_contains(capsys.readouterr().out, "mismatches: 0 of 22")


def test_an_unreadable_cases_file_exits_two(tmp_path: Path) -> None:
    check_equal(runner.main(["--cases", str(tmp_path / "none.json")]), runner.EXIT_CONFIG, "exit")
