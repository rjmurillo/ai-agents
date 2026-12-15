"""Replay the committed rows of the finished experiment and compare every value.

`workflow_value_run1_evidence.json` holds the values of `wv_report_gate.evidence`
over the 1764 rows of `runs.jsonl`. They come from the code of commit
`110cf2e144` (2026-12-15), which scored the experiment. A refactor of the scoring
modules must leave each number and verdict as it is. The test also checks that
the task table the report builder writes for the rows is the committed
`tasks.csv`, byte for byte.

The release gate line is compared by its verdict words, harness names, track
names, and numbers, not by its wording, so a rewrite of its sentences that keeps
those values passes.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING

from evals.workflow_value import wv_report, wv_report_gate
from tests.evals.workflow_value_support import registered
from tests.require_support import require as verify

if TYPE_CHECKING:
    from collections.abc import Iterator

    from evals.workflow_value.wv_types import Doc

REPO = Path(__file__).resolve().parents[2]
RUN1_ROWS = REPO / "evals" / "reports" / "workflow-value-paired-2026-12-15" / "runs.jsonl"
RUN1_CSV = RUN1_ROWS.with_name("tasks.csv")
GOLDEN = Path(__file__).with_name("workflow_value_run1_evidence.json")
GATE_TOKEN = re.compile(
    r"\b(?:not met|met|no reading|wins|ties|loses)\b|\b(?:claude|codex)\b"
    r"|\b[a-z]+(?:-[a-z]+)+\b|\d+(?:\.\d+)?"
)
FREEZE = "110cf2e1440000000000000000000000000000aa"
DATE = "2026-12-15"


def load_rows() -> list[Doc]:
    """Read the committed rows of the finished experiment.

    Returns:
        One document per line of `RUN1_ROWS`.
    """
    lines = RUN1_ROWS.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def frozen_protocol() -> Doc:
    """Copy the protocol with its status set to `frozen`.

    Returns:
        The copy.
    """
    return {**registered("protocol.json"), "status": "frozen"}


def _plain(value: object) -> object:
    if hasattr(value, "_asdict"):
        return {key: _plain(item) for key, item in value._asdict().items()}
    if isinstance(value, dict):
        return {
            ("|".join(map(str, key)) if isinstance(key, tuple) else str(key)): _plain(item)
            for key, item in value.items()
        }
    if isinstance(value, list | tuple):
        return [_plain(item) for item in value]
    return value


def run1_evidence(rows: list[Doc]) -> Doc:
    """Compute the evidence of the rows and reduce it to plain values.

    The scored rows become their positions in `rows`. The gate line becomes the
    count of its verdict words, harness names, track names, and numbers.

    Returns:
        The values, with every cell and every reading.
    """
    evidence = wv_report_gate.evidence(
        rows, frozen_protocol(), registered("tasks.json"), registered("splits.json")
    )
    place = {id(row): index for index, row in enumerate(rows)}
    plain: Doc = _plain(evidence)  # type: ignore[assignment]
    plain["scored"] = [place[id(row)] for row in evidence.scored]
    gate_line = evidence.tags.gate_line if evidence.tags else ""
    plain["tags"]["gate_line"] = dict(sorted(Counter(GATE_TOKEN.findall(gate_line)).items()))
    return plain


def _leaves(value: object, path: str = "") -> Iterator[tuple[str, object]]:
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _leaves(item, f"{path}/{key}")
    elif isinstance(value, list) and any(isinstance(item, dict | list) for item in value):
        for index, item in enumerate(value):
            yield from _leaves(item, f"{path}[{index}]")
    else:
        yield path, value


def test_the_evidence_of_the_committed_rows_equals_the_golden_values() -> None:
    golden = _leaves(json.loads(GOLDEN.read_text(encoding="utf-8")))
    current = _leaves(json.loads(json.dumps(run1_evidence(load_rows()))))
    expected, observed = dict(golden), dict(current)
    gone = sorted(set(expected) - set(observed))
    differ = [
        path for path in sorted(set(expected) & set(observed)) if expected[path] != observed[path]
    ]
    new = sorted(set(observed) - set(expected))
    verify(len(expected) > 700, f"the golden file holds {len(expected)} values")
    verify(not (gone or differ or new), f"gone {gone[:3]}, differ {differ[:3]}, new {new[:3]}")


def test_the_gate_line_holds_the_verdict_of_the_experiment() -> None:
    words = run1_evidence(load_rows())["tags"]["gate_line"]
    verify(words["not met"] == 1 and "met" not in words, f"{words}")
    verify(words["codex"] >= 1 and words["loses"] >= 1, f"{words}")


def test_the_task_table_of_the_committed_rows_is_the_committed_csv(tmp_path: Path) -> None:
    protocol = tmp_path / "protocol.json"
    protocol.write_text(json.dumps(frozen_protocol()), encoding="utf-8")
    out, table = tmp_path / "report.md", tmp_path / "tasks.csv"
    argv = ["--rows", str(RUN1_ROWS), "--protocol", str(protocol), "--out", str(out)]
    argv += ["--csv", str(table), "--freeze-commit", FREEZE, "--date", DATE]
    verify(wv_report.main(argv) == 0, "the report builder refused the committed rows")
    verify(table.read_bytes() == RUN1_CSV.read_bytes(), "tasks.csv differs from the committed file")
