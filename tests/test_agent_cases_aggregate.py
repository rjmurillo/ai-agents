"""`evals/agents/run.py` stores agent evidence with each run class (ADR-057 Amendment 2026-12-02).

The aggregate is written from the host result while the traces are local. A run with no
readable trace is `unknown`, and a paid pass refuses an `--out` that holds an earlier aggregate.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
_RUNNER = REPO / "evals/agents/run.py"
_SPEC = importlib.util.spec_from_file_location("agent_cases_aggregate", _RUNNER)
if not (_SPEC and _SPEC.loader):
    _MESSAGE = "cannot load evals/agents/run.py"
    raise ImportError(_MESSAGE)
run = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(run)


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
    if run.write_agent_aggregate(tmp_path) != run.EXIT_OK:
        pytest.fail("the aggregate was not written")
    stored = json.loads((tmp_path / run.AGGREGATE_FILE).read_text(encoding="utf-8"))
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
    if run.write_agent_aggregate(tmp_path) != run.EXIT_EXTERNAL:
        pytest.fail("a missing or bad result produced an aggregate")
    if (tmp_path / run.AGGREGATE_FILE).exists() or "aggregate:" not in capsys.readouterr().err:
        pytest.fail("an aggregate file was written or no reason was printed")


def test_a_paid_agent_pass_refuses_an_out_that_holds_an_aggregate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "work"
    out.mkdir()
    (out / run.AGGREGATE_FILE).write_text("{}", encoding="utf-8")
    code = run.main(["--agent", "qa", "--out", str(out)])
    stderr = capsys.readouterr().err
    if code != run.EXIT_CONFIG or "aggregate-result.json exists" not in stderr:
        pytest.fail(f"no refusal: exit {code}, stderr {stderr!r}")
