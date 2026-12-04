"""`evals/agents/run.py` stores agent evidence with each run class (ADR-057 Amendment 2026-12-02).

The aggregate is written from the host result while the traces are local. A run with no
readable trace is `unknown`, and a paid pass refuses an `--out` that holds an earlier aggregate.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from types import ModuleType

REPO = Path(__file__).resolve().parents[1]


def _load(name: str, relative: str) -> ModuleType:
    """Load one runner file under the repo root as a module.

    Returns:
        The loaded module.

    Raises:
        ImportError: The file has no import spec.
    """
    spec = importlib.util.spec_from_file_location(name, REPO / relative)
    if not (spec and spec.loader):
        msg = f"cannot load {relative}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run = _load("agent_cases_aggregate", "evals/agents/run.py")
_READ_RESULT = _load("agent_cases_aggregate_reader", "evals/skills/run.py").read_result


def _write(out: Path, model: str | None = None) -> int:
    """Write the aggregate with the reader `run.py` passes, from `evals/skills/run.py`."""
    return run.aggregate.write_agent_aggregate(out, model, read_result=_READ_RESULT)


def _host_result(out: Path, trace: str | None) -> None:
    grader = {"name": "rx", "passed": True, "weight": 1, "scored": True}
    run_record = {"graders": [grader], "score": 1.0, "tracePath": trace}
    case = {
        "name": "qa.c1",
        "graders": [{"name": "rx", "type": "regex"}],
        "arms": {"with": [run_record]},
    }
    (out / "result.json").write_text(json.dumps({"cases": [case]}), encoding="utf-8")


@pytest.mark.parametrize(
    ("text", "tools", "expected"),
    [("Done.", 2, "genuine"), ("I can't help with that", 0, "refusal"), (None, 0, "unknown")],
)
def test_the_agent_aggregate_stores_classes_from_local_traces(
    tmp_path: Path, text: str | None, tools: int, expected: str
) -> None:
    trace = None
    if text is not None:
        lines = [{"message": {"role": "assistant", "content": [{"type": "tool_use"}]}}] * tools
        answer = {"role": "assistant", "content": [{"type": "text", "text": text}]}
        lines.append({"message": answer})
        (tmp_path / "traces").mkdir()
        trace_file = tmp_path / "traces" / "t.jsonl"
        trace_file.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
        trace = str(trace_file)
    _host_result(tmp_path, trace)
    if _write(tmp_path) != run.EXIT_OK:
        pytest.fail("the aggregate was not written")
    stored = json.loads((tmp_path / run.aggregate.AGGREGATE_FILE).read_text(encoding="utf-8"))
    arms = stored["cases"][0]["arms"]
    record = arms["with"][0]
    if record.get("skilloptClass") != expected:
        pytest.fail(f"stored class {record.get('skilloptClass')!r}, expected {expected!r}")
    if trace is not None and record["tracePath"] != "traces/t.jsonl":
        pytest.fail(f"trace path not relative to --out: {record['tracePath']}")


@pytest.mark.parametrize("content", [None, "not json", "[]"])
def test_the_agent_aggregate_needs_a_result_object(
    tmp_path: Path, content: str | None, capsys: pytest.CaptureFixture[str]
) -> None:
    if content is not None:
        (tmp_path / "result.json").write_text(content, encoding="utf-8")
    if _write(tmp_path) != run.EXIT_EXTERNAL:
        pytest.fail("a missing or bad result produced an aggregate")
    written = (tmp_path / run.aggregate.AGGREGATE_FILE).exists()
    if written or "cannot use" not in capsys.readouterr().err:
        pytest.fail("an aggregate file was written or no reason was printed")


@pytest.mark.parametrize(
    "document",
    [
        {"cases": ["x"]},
        {"cases": [{"arms": {"with": [1]}}]},
        {"cases": [{"arms": {"with": [{"graders": []}], "without": [7]}}]},
        {"cases": [{"arms": {"with": [{"graders": [], "tracePath": 7}]}}]},
    ],
)
def test_a_malformed_host_result_exits_3_with_a_reason(
    tmp_path: Path, document: dict, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "result.json").write_text(json.dumps(document), encoding="utf-8")
    if _write(tmp_path) != run.EXIT_EXTERNAL:
        pytest.fail("a malformed host result did not exit 3")
    err = capsys.readouterr().err
    reason = "wrong shape" in err or "cannot use" in err
    if (tmp_path / run.aggregate.AGGREGATE_FILE).exists() or not reason:
        pytest.fail(f"an aggregate file was written or no reason was printed: {err!r}")


@pytest.mark.parametrize("document", [{"suite": 5, "cases": []}, {"cases": [{"arms": None}]}])
def test_a_result_the_skills_runner_refuses_gets_no_aggregate(
    tmp_path: Path, document: dict, capsys: pytest.CaptureFixture[str]
) -> None:
    """The aggregate and the runner read the result with one reader, so they cannot disagree."""
    (tmp_path / "result.json").write_text(json.dumps(document), encoding="utf-8")
    if _READ_RESULT(tmp_path / "result.json") is not None:
        pytest.fail(f"the skills runner reader accepted {document}")
    if _write(tmp_path) != run.EXIT_EXTERNAL:
        pytest.fail("a result the runner refuses did not exit 3")
    if (tmp_path / run.aggregate.AGGREGATE_FILE).exists():
        pytest.fail(f"an aggregate was written from {document}: {capsys.readouterr().err!r}")


def test_a_non_utf8_host_result_exits_3(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "result.json").write_bytes(b'{"cases": "\xff"}')
    if _write(tmp_path) != run.EXIT_EXTERNAL:
        pytest.fail("a non-UTF-8 result did not exit 3")
    if "cannot use" not in capsys.readouterr().err:
        pytest.fail("no reason was printed")


def test_a_failed_write_exits_3(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _host_result(tmp_path, None)
    (tmp_path / run.aggregate.AGGREGATE_FILE).mkdir()
    if _write(tmp_path) != run.EXIT_EXTERNAL:
        pytest.fail("a failed write did not exit 3")
    if "FAILED: cannot write" not in capsys.readouterr().err:
        pytest.fail("no reason was printed")


@pytest.mark.parametrize(
    ("rest", "expected"),
    [
        (["--out", "w", "--", "--model", "m1"], "m1"),
        (["--out", "w", "--", "--model=m2", "--runs", "3"], "m2"),
        (["--out", "w", "--", "--model", "m1", "--model", "m3"], "m3"),
        (["--model", "m4", "--out", "w"], None),
        (["--out", "w", "--", "--model"], None),
        (["--out", "w", "--", "--model= "], None),
    ],
)
def test_host_model_reads_only_the_host_flags(rest: list[str], expected: str | None) -> None:
    if run.aggregate.host_model(rest) != expected:
        pytest.fail(f"{rest}: got {run.aggregate.host_model(rest)!r}, expected {expected!r}")


@pytest.mark.parametrize("model", ["claude-opus-5-5", None])
def test_the_aggregate_records_the_pinned_model_only_when_given(
    tmp_path: Path, model: str | None
) -> None:
    _host_result(tmp_path, None)
    if _write(tmp_path, model) != run.EXIT_OK:
        pytest.fail("the aggregate was not written")
    stored = json.loads((tmp_path / run.aggregate.AGGREGATE_FILE).read_text(encoding="utf-8"))
    if model is None and "pinned_model" in stored:
        pytest.fail(f"pinned_model was stored without a host --model: {stored['pinned_model']!r}")
    if model is not None and stored.get("pinned_model") != model:
        pytest.fail(f"stored pinned_model {stored.get('pinned_model')!r}, expected {model!r}")
    agent_receipt = importlib.import_module("_skillopt_agent_receipt")
    attested = {"served_model": "claude-opus-5-5", "served_model_verified": False}
    findings = agent_receipt.model_findings(attested, stored)
    if bool(findings) != (model is None):
        pytest.fail(f"pinned_model {model!r} gave findings {findings}")


def test_unknown_runs_print_a_warning(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _host_result(tmp_path, None)
    if _write(tmp_path) != run.EXIT_OK:
        pytest.fail("the aggregate was not written")
    captured = capsys.readouterr()
    if "unknown=1" not in captured.out or "WARNING 1 run(s) are unknown" not in captured.err:
        pytest.fail(f"no class counts or warning: {captured!r}")


def test_genuine_runs_print_no_warning(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    lines = [{"message": {"role": "assistant", "content": [{"type": "tool_use"}]}}] * 2
    lines.append({"message": {"role": "assistant", "content": [{"type": "text", "text": "Done."}]}})
    trace = tmp_path / "t.jsonl"
    trace.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    _host_result(tmp_path, str(trace))
    if _write(tmp_path) != run.EXIT_OK:
        pytest.fail("the aggregate was not written")
    captured = capsys.readouterr()
    if "genuine=1" not in captured.out or "WARNING" in captured.err:
        pytest.fail(f"unexpected output: {captured!r}")


def test_a_paid_agent_pass_refuses_an_out_that_holds_an_aggregate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "work"
    out.mkdir()
    (out / run.aggregate.AGGREGATE_FILE).write_text("{}", encoding="utf-8")
    code = run.main(["--agent", "qa", "--out", str(out)])
    stderr = capsys.readouterr().err
    if code != run.EXIT_CONFIG or "aggregate-result.json exists" not in stderr:
        pytest.fail(f"no refusal: exit {code}, stderr {stderr!r}")
