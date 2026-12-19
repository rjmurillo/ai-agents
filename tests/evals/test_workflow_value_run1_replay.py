"""Replay the committed rows of the finished experiment and compare every value.

`workflow_value_run1_evidence.json` holds the values of `wv_report_cells.evidence`
over the 1764 rows of `runs.jsonl`. They come from the code of commit
`110cf2e144` (2026-12-15), which scored the experiment. A refactor of the scoring
modules must leave each number and verdict as it is. The test also checks that
the task table the report builder writes for the rows is the committed
`tasks.csv`, byte for byte.

The protocol is the frozen file that sits in the run-1 folder, so the freeze of a
later run cannot change what this test checks. The release gate line is compared
as the ordered list of its verdict words, harness names, arm names, tag names,
track names, and numbers, not by its wording, so a rewrite of its sentences that
keeps those values in that order passes and a swap of two harnesses fails.
The scoring modules now read the gated acceptance (ADR-132 rule 2.2). The golden file
holds the judged reading of the experiment, so the test compares it with the advisory
values (`judged_costs`, `advisory`) of the current evidence. The golden `aa` and `dollars`
parts and the part files were built from the judged reading. The part files cannot be
rebuilt byte for byte, so the test pins the bytes of the committed files (ADR-132 lines
322 to 324: runs 1 and 2 stay as prior runs with their bytes unchanged).
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

from evals.workflow_value import (
    wv_report,
    wv_report_cells,
    wv_report_gate,
    wv_splits,
    wv_splits_gate,
)
from tests.evals.workflow_value_support import registered
from tests.require_support import require as verify

if TYPE_CHECKING:
    from collections.abc import Iterator

    from evals.workflow_value.wv_types import Doc, Json

REPO = Path(__file__).resolve().parents[2]
RUN1_ROWS = REPO / "evals" / "reports" / "workflow-value-paired-2026-12-15" / "run-1" / "runs.jsonl"
RUN1_CSV = RUN1_ROWS.with_name("tasks.csv")
RUN1_PROTOCOL = RUN1_ROWS.with_name("protocol.json")
PART_FILES = ("claude.md", "codex.md", "splits.md")
PART_DIGESTS = {
    "claude.md": "3b411bb7e024cbf3182cd7b695e7ed85703442a94a5dd2cc0b9706fa2831e224",
    "codex.md": "86ea8112db532384d6774fba0bd7398e3b03aed2a32d8e55bb14bf01e3eeaad9",
    "splits.md": "208ba51529f2f9caeaa5e1d4783b4a7f4b2fefa44fccd641a2a0e712dc3a9692",
}
GOLDEN = Path(__file__).with_name("workflow_value_run1_evidence.json")
GATE_TOKEN = re.compile(
    r"\b(?:not met|met|no reading|wins|ties|loses|claude|codex|toolkit|lean|judgment|procedure)\b"
    r"|\b[a-z]+(?:-[a-z]+)+\b|\d+(?:\.\d+)?"
)
MIN_VALUES = 700
FREEZE = "110cf2e1442da6c69c6cb5c1ce0d2dc7758b9a13"
DATE = "2026-12-15"


def load_rows() -> list[Doc]:
    """Read the committed rows of the finished experiment.

    Returns:
        One document per line of `RUN1_ROWS`.
    """
    lines = RUN1_ROWS.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def frozen_protocol() -> Doc:
    """Read the protocol of the freeze from the run-1 folder.

    Returns:
        The protocol, with the `frozen` block it was committed with.
    """
    return json.loads(RUN1_PROTOCOL.read_text(encoding="utf-8"))


def _plain(value: Json) -> Json:
    if hasattr(value, "_asdict"):
        value = value._asdict()
    if isinstance(value, dict):
        return {
            "|".join(map(str, key)) if isinstance(key, tuple) else key: _plain(item)
            for key, item in value.items()
        }
    return [_plain(item) for item in value] if isinstance(value, list | tuple) else value


def run1_evidence(rows: list[Doc]) -> Doc:
    """Compute the evidence of the rows and reduce it to plain values.

    The scored rows become their positions in `rows`. The gate line becomes the
    ordered list of its verdict words, harness names, tag names, track names, and numbers.

    Returns:
        The values, with every cell and every reading.
    """
    evidence = wv_report_cells.evidence(
        rows, frozen_protocol(), registered("tasks.json"), registered("splits.json")
    )
    place = {id(row): index for index, row in enumerate(rows)}
    plain: Doc = _plain(evidence)
    for part in (plain["tracks"], plain["tags"]["cells"]):
        part["costs"], part["readings"] = part.pop("judged_costs"), part.pop("advisory")
        for name in ("aa", "dollars", "cost_only"):
            part.pop(name)
    plain["scored"] = [place[id(row)] for row in evidence.scored]
    gate_line = evidence.tags.gate_line if evidence.tags else ""
    # The source and owner sentence is the same text for every run. It adds no verdict word.
    plain["tags"]["gate_line"] = GATE_TOKEN.findall(
        gate_line.removesuffix(wv_splits_gate.GATE_SOURCE)
    )
    return plain


def _leaves(value: Json, path: str = "") -> Iterator[tuple[str, Json]]:
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _leaves(item, f"{path}/{key}")
    elif isinstance(value, list) and any(isinstance(item, dict | list) for item in value):
        for index, item in enumerate(value):
            yield from _leaves(item, f"{path}[{index}]")
    else:
        yield path, value


def test_the_evidence_of_the_committed_rows_equals_the_golden_values() -> None:
    golden_doc = json.loads(GOLDEN.read_text(encoding="utf-8"))
    for part in (golden_doc["tracks"], golden_doc["tags"]["cells"]):
        part.pop("aa")
        part.pop("dollars")
    golden = _leaves(golden_doc)
    current = _leaves(run1_evidence(load_rows()))
    expected, observed = dict(golden), dict(current)
    gone = sorted(set(expected) - set(observed))
    differ = [
        path for path in sorted(set(expected) & set(observed)) if expected[path] != observed[path]
    ]
    new = sorted(set(observed) - set(expected))
    verify(len(expected) > MIN_VALUES, f"the golden file holds {len(expected)} values")
    verify(not (gone or differ or new), f"gone {gone[:3]}, differ {differ[:3]}, new {new[:3]}")


def test_the_judged_aa_control_of_the_committed_rows_equals_the_golden_values() -> None:
    """The golden `aa` parts hold the judged A/A control of the experiment.

    The report reads the gated control, so this test reads the judged one from the
    advisory costs and compares each value with the golden file.

    Raises:
        AssertionError: When run 1 has no tag cells.
    """
    golden_doc = json.loads(GOLDEN.read_text(encoding="utf-8"))
    evidence = wv_report_cells.evidence(
        load_rows(), frozen_protocol(), registered("tasks.json"), registered("splits.json")
    )
    if evidence.tags is None:
        msg = "run 1 has no tag cells"
        raise AssertionError(msg)
    tracks = sorted(registered("tasks.json")["tracks"])
    parts = (
        ("tracks", evidence.tracks, tracks, golden_doc["tracks"]["aa"]),
        ("tags", evidence.tags.cells, list(wv_splits.TAGS), golden_doc["tags"]["cells"]["aa"]),
    )
    for label, cells, names, golden in parts:
        judged = wv_report_gate.aa_controls(
            cells.judged_costs, evidence.harnesses, names, cells.band
        )
        expected, observed = dict(_leaves(golden)), dict(_leaves(_plain(judged)))
        verify(bool(expected), f"the golden {label} A/A part is empty")
        differ = sorted(
            k for k in expected.keys() | observed.keys() if expected.get(k) != observed.get(k)
        )
        verify(not differ, f"{label} A/A differs from the golden file at {differ[:3]}")


def test_the_gate_line_holds_the_verdict_of_the_experiment() -> None:
    words = run1_evidence(load_rows())["tags"]["gate_line"]
    verify(words[0] == "not met" and "met" not in words[1:], f"{words}")
    verify(words.count("loses") >= 1 and "review-pr" in words, f"{words}")


def test_the_gate_line_names_the_harness_of_each_second_rater_reading() -> None:
    words = run1_evidence(load_rows())["tags"]["gate_line"]
    tail = words[-5:]
    verify(tail == ["judgment", "claude", "ties", "codex", "loses"], f"{tail}")


def _build(out: Path) -> Path:
    argv = ["--rows", str(RUN1_ROWS), "--protocol", str(RUN1_PROTOCOL), "--out", str(out)]
    argv += ["--csv", str(out / "tasks.csv"), "--freeze-commit", FREEZE, "--date", DATE]
    verify(wv_report.main(argv) == 0, "the report builder refused the committed rows")
    return out


def test_the_task_table_of_the_committed_rows_is_the_committed_csv(tmp_path: Path) -> None:
    table = _build(tmp_path / "out") / "tasks.csv"
    verify(table.read_bytes() == RUN1_CSV.read_bytes(), "tasks.csv differs from the committed file")


def test_the_part_files_of_the_committed_rows_keep_their_bytes() -> None:
    differ = [
        name
        for name, digest in PART_DIGESTS.items()
        if hashlib.sha256(RUN1_ROWS.with_name(name).read_bytes()).hexdigest() != digest
    ]
    verify(not differ, f"differ from the digest of the committed files: {differ}")


def test_the_report_builder_still_builds_the_parts_of_run_1(tmp_path: Path) -> None:
    out = _build(tmp_path / "out")
    for name in PART_FILES:
        text = (out / name).read_text(encoding="utf-8")
        verify("Advisory: not part of the gated signal" in text, f"{name} has no advisory label")
