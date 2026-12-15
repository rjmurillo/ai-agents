"""Tests for `render` and `main` of evals/workflow_value/wv_report.py.

Expected values are worked by hand.
"""

from __future__ import annotations

import copy
import csv
import io
import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_report as wr
from tests.evals.workflow_value_report_support import (
    PROTOCOL,
    SOL,
    SONNET,
    TASKS,
    cells,
    row,
    section,
)
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc


def _render_rows(aa_tokens: int = 1000) -> list[Doc]:
    rows = []
    for harness, model in (("claude", SONNET), ("codex", SOL)):
        rows += [
            row(harness=harness, served_models=[model], requested_model=model),
            row(harness=harness, arm="toolkit", tokens=500, served_models=[model]),
            row(harness=harness, arm="aa", tokens=aa_tokens, served_models=[model]),
        ]
    rows.extend(
        [
            row(arm="lean", tokens=900),
            row(track="babysit-pr", arm="toolkit", started_skills=["babysit-pr"]),
        ]
    )
    return rows


def test_render_has_section_per_harness_with_model_and_notes():
    notes = {"summary": " SUMMARY TEXT ", "method": "METHOD TEXT", "limits": "LIMITS TEXT"}
    text = wr.render(_render_rows(), PROTOCOL, TASKS, notes)
    verify(text.startswith("# T\n"))
    verify(text.endswith("\n"))
    verify(not text.endswith("\n\n"))
    verify(f"## claude: model `{SONNET}`" in text)
    verify(f"## codex: model `{SOL}`" in text)
    verify(text.index("## claude:") < text.index("## codex:"))
    for needle in ("SUMMARY TEXT", "METHOD TEXT", "LIMITS TEXT", "## Verdict per workflow track"):
        verify(needle in text)
    for needle in ("## PR babysitting track: routing", "## Validity", "### Per-task table"):
        verify(needle in text)
    verify(text.index("## Validity") < text.index("LIMITS TEXT"))


def test_render_lean_verdict_column_omits_harness_without_lean_arm():
    text = wr.render(_render_rows(), PROTOCOL, TASKS, {})
    lean = section(text, "### lean against base").split("\n### ", 1)[0]
    toolkit = section(text, "### toolkit against base").split("\n### ", 1)[0]
    verify_equal(cells(lean.strip().splitlines()[0]), ["Track", "claude"])
    verify_equal(cells(toolkit.strip().splitlines()[0]), ["Track", "claude", "codex"])


def test_render_omits_lean_heading_when_no_harness_has_it():
    cfg = copy.deepcopy(PROTOCOL)
    cfg["harnesses"]["claude"]["arms"] = ["base", "toolkit", "aa"]
    text = wr.render(_render_rows(), cfg, TASKS, {})
    verify("### lean against base" not in text)
    verify("### toolkit against base" in text)


def test_render_aa_heading_inside_when_every_track_ties():
    text = wr.render(_render_rows(), PROTOCOL, TASKS, {})
    verify_equal(text.count("### A/A control: holds"), 2)
    verify("OUTSIDE" not in text)


def test_render_aa_heading_says_outside_for_the_harness_whose_track_is_outside():
    rows = [
        {**r, "tokens": 3000} if r["harness"] == "claude" and r["arm"] == "aa" else r
        for r in _render_rows()
    ]
    text = wr.render(rows, PROTOCOL, TASKS, {})
    claude = section(text, "## claude:").split("## codex:")[0]
    verify("### A/A control: does not hold (outside band)" in claude)
    verify("### A/A control: holds" in section(text, "## codex:"))
    verify("OUTSIDE" not in text)


def test_render_without_notes_still_renders():
    text = wr.render([], PROTOCOL, TASKS, {})
    verify(text.startswith("# T\n"))
    verify(f"model `{SONNET}`" in text)


def _write_inputs(tmp_path: Path) -> tuple[Path, Path, Path]:
    rows_path = tmp_path / "runs.jsonl"
    lines = [json.dumps(r) for r in _render_rows()]
    rows_path.write_text("\n\n".join(lines) + "\n", encoding="utf-8")
    protocol = tmp_path / "protocol.json"
    protocol.write_text(json.dumps(PROTOCOL), encoding="utf-8")
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "summary.md").write_text("MAIN SUMMARY", encoding="utf-8")
    (notes / "ignored.txt").write_text("NOT A NOTE", encoding="utf-8")
    return rows_path, protocol, notes


def test_main_writes_report_and_csv(tmp_path, capsys):
    rows_path, protocol, notes = _write_inputs(tmp_path)
    out, csv_path = tmp_path / "out", tmp_path / "per-task.csv"
    argv = ["--rows", str(rows_path), "--protocol", str(protocol), "--notes", str(notes),
            "--out", str(out), "--csv", str(csv_path), "--no-splits"]  # fmt: skip
    verify_equal(wr.main(argv), 0)
    report = (out / "report.md").read_text(encoding="utf-8")
    verify(report.startswith("# T\n"))
    verify("MAIN SUMMARY" in report)
    verify("NOT A NOTE" not in report)
    parsed = list(csv.DictReader(io.StringIO(csv_path.read_text(encoding="utf-8"))))
    verify_equal(len(parsed), len(_render_rows()))
    verify_equal(
        capsys.readouterr().out, f"wrote 4 files to {out} from {len(_render_rows())} rows\n"
    )


def test_main_without_csv_or_notes_writes_only_report(tmp_path):
    rows_path, protocol, _ = _write_inputs(tmp_path)
    out = tmp_path / "out"
    argv = ["--rows", str(rows_path), "--protocol", str(protocol), "--out", str(out)]
    verify_equal(wr.main([*argv, "--no-splits"]), 0)
    verify((out / "report.md").is_file())
    verify("MAIN SUMMARY" not in (out / "report.md").read_text(encoding="utf-8"))
    verify(not (tmp_path / "per-task.csv").exists())


def test_main_missing_rows_argument_exits_with_usage_error(tmp_path):
    with pytest.raises(SystemExit) as exc:
        wr.main(["--out", str(tmp_path / "r")])
    verify_equal(exc.value.code, 2)
