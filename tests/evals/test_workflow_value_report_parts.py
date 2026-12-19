"""Tests for the part files of the report: `render_parts` against the one-text `render`."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_freeze, wv_report, wv_report_notes, wv_report_publish
from tests.evals.workflow_value_replicate_support import (
    DATE,
    FREEZE,
    RUN1_ROWS,
    frozen_protocol,
)
from tests.evals.workflow_value_support import registered
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc

MAX_LINES = 300
NOTES = {
    "summary": "## Summary\n\nSUMMARY LINE",
    "method": "## Method\n\nMETHOD LINE\n\n| m1 | m2 |\n|---|---|\n| 1 | 2 |",
    "limits": "## Limits\n\nLIMITS LINE",
}
NOTE_LINES = {line for text in NOTES.values() for line in text.splitlines() if line.strip()}
HEADINGS = {
    "report.md": [
        "Coverage",
        "Summary",
        "Verdict per workflow track",
        "Verdict per registered pair",
        "Parts",
        "Limits",
    ],
    "splits.md": ["Verdict per task tag", "Corrections by type, per arm"],
    "claude.md": ["claude: model `claude-sonnet-5-5`"],
    "codex.md": ["codex: model `gpt-6.2-sol`"],
    "record.md": [
        "Method",
        "PR babysitting track: routing",
        "Validity",
        "Discarded attempts",
        "Token breakdown",
    ],
}


def _inputs() -> tuple[list[Doc], Doc]:
    lines = RUN1_ROWS.read_text(encoding="utf-8").splitlines()
    cfg = wv_report_notes.with_stamp(frozen_protocol(), wv_report_notes.Stamp(FREEZE, DATE))
    return [json.loads(line) for line in lines if line.strip()], cfg


def _parts(notes: dict[str, str] | None = None) -> dict[str, str]:
    rows, cfg = _inputs()
    return wv_report.render_parts(
        rows,
        cfg,
        registered("tasks.json"),
        notes if notes is not None else NOTES,
        registered("splits.json"),
    )


def _non_empty(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip()]


def _headings(text: str) -> list[str]:
    return [line[3:] for line in text.splitlines() if line.startswith("## ")]


def test_every_part_has_its_pinned_section_headings() -> None:
    parts = _parts()
    verify_equal(list(parts), list(HEADINGS))
    for name, expected in HEADINGS.items():
        found = _headings(parts[name])
        verify_equal(found, expected)


def test_every_part_is_short_and_starts_with_the_title_and_the_same_header_line() -> None:
    parts = _parts()
    heads = set()
    for name, text in parts.items():
        lines = _non_empty(text)
        verify(len(text.splitlines()) <= MAX_LINES, f"{name} has {len(text.splitlines())} lines")
        verify(lines[0].startswith("# "), f"{name} starts with {lines[0]!r}")
        verify(not text.splitlines()[1], f"{name}: no blank line after the title")
        heads.add(lines[1])
    verify_equal(len(heads), 1)
    verify(heads.pop().startswith(f"Protocol frozen at commit {FREEZE[:10]}"))


def test_the_parts_hold_the_lines_of_the_one_text_report_in_the_same_order() -> None:
    rows, cfg = _inputs()
    whole = wv_report.render(rows, cfg, registered("tasks.json"), NOTES, registered("splits.json"))
    parts = _parts()
    joined = "\n".join(parts[name] for name in HEADINGS)
    title, header = _non_empty(whole)[:2]
    extra = {"## Parts"} | {line for line in _non_empty(joined) if line.startswith("- [")}
    kept = [
        line
        for line in _non_empty(joined)
        if line not in extra and not (line.startswith("# ") and line != title)
    ]
    kept = [*kept[:2], *[line for line in kept[2:] if line not in {title, header}]]
    expected = _non_empty(whole)
    verify_equal(
        [x for x in kept if x not in NOTE_LINES], [x for x in expected if x not in NOTE_LINES]
    )
    verify_equal([x for x in kept if x.startswith("|")].count("| m1 | m2 |"), 1)
    for line in NOTE_LINES:
        verify_equal(kept.count(line), expected.count(line))


def test_the_note_sections_land_where_the_layout_puts_them() -> None:
    parts = _parts()
    verify("LIMITS LINE" in parts["report.md"] and "SUMMARY LINE" in parts["report.md"])
    verify("METHOD LINE" in parts["record.md"] and "| m1 | m2 |" in parts["record.md"])
    verify("METHOD LINE" not in parts["report.md"] + parts["splits.md"] + parts["claude.md"])


def test_the_parts_list_links_each_other_file_with_a_relative_link() -> None:
    parts = _parts()
    links = re.findall(r"^- \[([^\]]+)\]\(([^)]+)\): ", parts["report.md"], flags=re.MULTILINE)
    verify_equal([name for name, _ in links], [name for name in parts if name != "report.md"])
    verify_equal([name for name, target in links if name != target], [])


def test_a_status_note_stands_directly_under_the_header_line() -> None:
    text = _parts({**NOTES, "status": "STATUS NOTE"})["report.md"]
    lines = text.splitlines()
    verify_equal(lines[2][:8], "Protocol")
    verify_equal(lines[4], "STATUS NOTE")
    verify_equal(lines[6], "## Coverage")
    verify("STATUS NOTE" not in _parts()["report.md"])
    verify(
        "STATUS NOTE"
        not in "".join(t for n, t in _parts({"status": "STATUS NOTE"}).items() if n != "report.md")
    )


def test_a_report_without_splits_has_no_splits_file_and_no_link_to_it() -> None:
    rows, cfg = _inputs()
    parts = wv_report.render_parts(rows, cfg, registered("tasks.json"), NOTES, None)
    verify("splits.md" not in parts and "splits.md" not in parts["report.md"], f"{list(parts)}")


def test_a_withheld_report_is_the_one_file_report_md() -> None:
    rows, cfg = _inputs()
    parts = wv_report.render_parts(
        rows[1:], cfg, registered("tasks.json"), NOTES, registered("splits.json")
    )
    verify_equal(list(parts), ["report.md"])
    verify(wv_report_notes.NOT_COMPLETE in parts["report.md"])


def test_a_frozen_report_waits_for_the_selected_codex_attempts_provider_model() -> None:
    rows, cfg = _inputs()
    row = next(
        row for row in rows if row["harness"] == "codex" and row.get("gated", row["accepted"])
    )
    row["served_models"] = []
    parts = wv_report.render_parts(
        rows, cfg, registered("tasks.json"), NOTES, registered("splits.json")
    )
    verify_equal(list(parts), ["report.md"])
    verify(row["run_id"] in parts["report.md"])
    verify("without matching provider model evidence" in parts["report.md"])


def test_main_writes_the_files_into_a_new_folder_and_refuses_a_file(tmp_path: Path) -> None:
    protocol = tmp_path / "protocol.json"
    protocol.write_text(json.dumps(frozen_protocol()), encoding="utf-8")
    argv = ["--rows", str(RUN1_ROWS), "--protocol", str(protocol)]
    argv += ["--freeze-commit", FREEZE, "--date", DATE]
    out = tmp_path / "new" / "report"
    verify_equal(wv_report.main([*argv, "--out", str(out)]), 0)
    verify_equal(sorted(p.name for p in out.iterdir()), sorted(HEADINGS))
    taken = tmp_path / "taken.md"
    taken.write_text("x", encoding="utf-8")
    verify_equal(wv_report.main([*argv, "--out", str(taken)]), 2)


def test_main_removes_stale_report_parts_and_keeps_other_files(tmp_path: Path) -> None:
    protocol = tmp_path / "protocol.json"
    protocol.write_text(json.dumps(frozen_protocol()), encoding="utf-8")
    argv = ["--protocol", str(protocol), "--freeze-commit", FREEZE, "--date", DATE]
    out = tmp_path / "report"
    verify_equal(wv_report.main(["--rows", str(RUN1_ROWS), *argv, "--out", str(out)]), 0)
    (out / "registration.md").write_text("keep", encoding="utf-8")
    partial = tmp_path / "partial.jsonl"
    lines = RUN1_ROWS.read_text(encoding="utf-8").splitlines()
    partial.write_text("\n".join(lines[1:]) + "\n", encoding="utf-8")
    verify_equal(wv_report.main(["--rows", str(partial), *argv, "--out", str(out)]), 0)
    verify_equal(sorted(p.name for p in out.iterdir()), ["registration.md", "report.md"])
    verify_equal((out / "registration.md").read_text(encoding="utf-8"), "keep")


@pytest.mark.parametrize(("binding", "exit_code"), [("missing", 2), ("different", 2), ("match", 0)])
def test_a_new_freeze_requires_rows_bound_to_its_protocol(
    tmp_path: Path, binding: str, exit_code: int
) -> None:
    protocol = tmp_path / "protocol.json"
    cfg = frozen_protocol()
    cfg["frozen"][wv_freeze.ROW_PROTOCOL_BINDING] = True
    protocol.write_text(json.dumps(cfg), encoding="utf-8")
    argv = ["--protocol", str(protocol), "--freeze-commit", FREEZE, "--date", DATE]
    out = tmp_path / "report"
    rows_path = RUN1_ROWS
    if binding != "missing":
        rows = wv_report.load_rows(RUN1_ROWS)
        source = wv_freeze.sha256_file(protocol) if binding == "match" else "0" * 64
        bound_rows = [{**row, "protocol_sha256": source} for row in rows]
        rows_path = tmp_path / "rows.jsonl"
        rows_path.write_text(
            "".join(json.dumps(row) + "\n" for row in bound_rows), encoding="utf-8"
        )
    verify_equal(wv_report.main(["--rows", str(rows_path), *argv, "--out", str(out)]), exit_code)
    verify_equal(out.exists(), exit_code == 0)


def test_an_interrupted_replacement_withholds_the_index_and_recovers_stale_parts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = tmp_path / "report.md"
    retired = tmp_path / "retired.md"
    wv_report_publish.publish(tmp_path, {"report.md": "# Old\n", "retired.md": "old verdict"})
    unlink = Path.unlink

    def interrupt(path: Path, *, missing_ok: bool = False) -> None:
        if path == retired:
            msg = "interrupted removal"
            raise OSError(msg)
        unlink(path, missing_ok=missing_ok)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", interrupt)
        with pytest.raises(OSError, match="interrupted removal"):
            wv_report_publish.publish(tmp_path, {"report.md": "withheld"})
    verify(not report.exists())
    wv_report_publish.publish(tmp_path, {"report.md": "withheld"})
    verify_equal(list(tmp_path.iterdir()), [report])
    verify_equal(report.read_text(encoding="utf-8").splitlines()[-1], "withheld")


def test_report_prose_does_not_mark_other_files_for_removal(tmp_path: Path) -> None:
    other = tmp_path / "registration.md"
    other.write_text("keep", encoding="utf-8")
    old = {"report.md": "# Old\n\n## Parts\n\n- [registration.md](registration.md): prose\n"}
    wv_report_publish.publish(tmp_path, old)
    wv_report_publish.publish(tmp_path, {"report.md": "# New\n"})
    verify_equal(other.read_text(encoding="utf-8"), "keep")
