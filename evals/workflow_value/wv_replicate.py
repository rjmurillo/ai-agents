"""Replication summary of two runs of the same experiment, in one Markdown file.

Each run is scored alone: `wv_report_cells.evidence` runs once per run, never over
the rows of both runs together. The file holds the verdict of each track and task tag
in both runs and whether it changed, the A/A control, the accepted outcomes, and the
spend. One run is the run of record. The other is the prior run. This module and
`wv_replicate_tables` decide no verdict and no ratio. They add up counts, tokens, and
dollars for display, and show the lowest and highest A/A ratio.

Each run needs a frozen protocol: a pilot is no run of record and no prior run. The
`frozen` block of each run must hold the hash of `tasks.json` and of `splits.json`, and
the `--tasks` and `--splits` files must match those hashes (`wv_report_inputs`). The
protocol of each run may differ in its `frozen` block only. A run that differs in any
other field (`wv_freeze.fields_digest`) or in completeness gets no summary: exit 2.

Usage:

    uv run --frozen python -m evals.workflow_value.wv_replicate \
        --run "<label>|<rows.jsonl>|<protocol.json>|<freeze commit>" \
        --run "<label>|<rows.jsonl>|<protocol.json>|<freeze commit>" \
        --record <label of the run of record> --notes <dir> --date <YYYY-MM-DD> \
        --link "<label>|<relative path of its report.md>" --out <file.md>

`--notes` may hold `summary.md` and `limits.md`. Exit codes: 0 written, 2 input error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from . import wv_freeze, wv_report_cells, wv_report_gate, wv_report_notes
from .wv_replicate_tables import (
    Run,
    aa_lines,
    accepted_lines,
    changed_sentence,
    replication_lines,
)
from .wv_report import load_rows, splits_problems
from .wv_report_cost import spend_lines
from .wv_report_gate import is_frozen
from .wv_report_inputs import freeze_problems
from .wv_slot_check import slot_problems

if TYPE_CHECKING:
    from .wv_types import Doc

HERE = Path(__file__).resolve().parent
RUN_FIELDS, LINK_FIELDS, RUN_COUNT = 4, 2, 2


def split_spec(spec: str, fields: int, flag: str) -> list[str]:
    """Split a `--run` or `--link` value at its bars.

    Returns:
        The fields, with spaces trimmed.

    Raises:
        ValueError: When the value does not hold exactly `fields` non-empty fields.
    """
    parts = [part.strip() for part in spec.split("|")]
    if len(parts) != fields or not all(parts):
        msg = f"{flag} needs {fields} fields split by a bar, got {spec!r}"
        raise ValueError(msg)
    return parts


def _fields(cfg: Doc) -> str:
    """Hash the protocol as loaded from disk: no `frozen` block, no stamp keys.

    Returns:
        The digest of `wv_freeze.fields_digest`.
    """
    stamp = (wv_report_notes.COMMIT_KEY, wv_report_notes.DATE_KEY)
    return wv_freeze.fields_digest({k: v for k, v in cfg.items() if k not in stamp})


def protocol_problems(runs: list[Run]) -> list[str]:
    """Compare the protocols of both runs.

    Returns:
        One line when the protocol fields differ, else none. The frozen hash of each task
        file is checked per run by `wv_report_inputs.freeze_problems`.
    """
    if _fields(runs[0].cfg) != _fields(runs[1].cfg):
        return ["the protocols differ in their fields (the `frozen` block aside)"]
    return []


def render(runs: list[Run], record: str, notes: dict[str, str], links: list[list[str]]) -> str:
    """Write the replication summary of two runs.

    Returns:
        The Markdown text, ending in one newline.
    """
    title = runs[1].cfg["title"] if runs[1].label == record else runs[0].cfg["title"]
    lines = [f"# {title}: replication of two runs", ""]
    for run in runs:
        role = "run of record" if run.label == record else "prior run"
        sha = (run.stamp.freeze_commit or "unknown")[: wv_report_notes.SHORT_SHA]
        where = wv_report_notes.anchor(run.cfg, run.stamp)
        lines.append(f"- {run.label}: freeze commit {sha}, {len(run.rows):,} rows, {role}. {where}")
    lines.append("")
    summary = notes.get("summary", "").strip()
    lines += [summary, ""] if summary else []
    lines += replication_lines(runs) + aa_lines(runs) + accepted_lines(runs) + spend_lines(runs)
    lines += ["## Verdict changes", "", changed_sentence(runs), ""]
    limits = notes.get("limits", "").strip()
    lines += [limits, ""] if limits else []
    lines += ["## Reports", "", *[f"- [{label}]({path})" for label, path in links], ""]
    return "\n".join(lines).rstrip() + "\n"


def _load_run(spec: str, args: argparse.Namespace, tasks: Doc, splits: Doc) -> Run:
    """Read one run and compute its evidence over its own rows.

    Returns:
        The run.

    Raises:
        ValueError: When the spec, the protocol, the task files, the stamp, the splits,
            or the completeness is wrong.
    """
    label, rows_path, protocol_path, freeze = split_spec(spec, RUN_FIELDS, "--run")
    rows = load_rows(Path(rows_path))
    cfg = json.loads(Path(protocol_path).read_text(encoding="utf-8"))
    if not is_frozen(cfg):
        msg = f"run {label!r}: the protocol is not frozen, so the run is a pilot"
        raise ValueError(msg)
    problems = freeze_problems(label, cfg, args.tasks, args.splits) or slot_problems(
        label, rows, cfg, tasks
    )
    if problems:
        raise ValueError("\nerror: ".join(problems))
    date = args.date
    stamp = wv_report_notes.make_stamp(cfg, freeze, date)
    if wv_report_gate.withhold_verdict(rows, cfg, tasks):
        msg = f"run {label!r} is not complete: the stopping rule gives no verdict"
        raise ValueError(msg)
    problems = splits_problems(rows, splits, tasks)
    if problems:
        msg = "\n".join([f"splits.json does not fit the rows of run {label!r}:", *problems])
        raise ValueError(msg)
    cfg = wv_report_notes.with_stamp(cfg, stamp)
    return Run(label, rows, cfg, stamp, wv_report_cells.evidence(rows, cfg, tasks, splits))


def _inputs(args: argparse.Namespace, tasks: Doc, splits: Doc) -> tuple[list[Run], list[list[str]]]:
    """Load both runs and check the options and the protocols.

    Returns:
        The two runs and the link fields.

    Raises:
        ValueError: When an option is wrong or the runs are not comparable.
    """
    runs = [_load_run(spec, args, tasks, splits) for spec in args.run]
    links = [split_spec(spec, LINK_FIELDS, "--link") for spec in args.link]
    labels = [run.label for run in runs]
    if len(runs) != RUN_COUNT or len(set(labels)) != RUN_COUNT or args.record not in labels:
        msg = f"need two --run values with different labels and --record one of them: {labels}"
        raise ValueError(msg)
    if unknown := [label for label, _ in links if label not in labels]:
        msg = f"--link names a label that no --run has: {unknown}"
        raise ValueError(msg)
    if problems := protocol_problems(runs):
        raise ValueError("\n".join(["the two runs are not comparable:", *problems]))
    return runs, links


def _notes(folder: Path | None) -> dict[str, str]:
    """Read the `*.md` notes of the `--notes` folder.

    Returns:
        File stem to text. Empty without a folder.

    Raises:
        ValueError: When the folder does not exist.
    """
    if folder is None:
        return {}
    if not folder.is_dir():
        msg = f"--notes folder does not exist: {folder}"
        raise ValueError(msg)
    return {p.stem: p.read_text(encoding="utf-8") for p in sorted(folder.glob("*.md"))}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--run", action="append", default=[], required=True)
    parser.add_argument("--record", required=True, help="label of the run of record")
    parser.add_argument("--link", action="append", default=[], help="label|path of a report")
    parser.add_argument("--notes", type=Path)
    parser.add_argument("--date", required=True, help="summary date, YYYY-MM-DD")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--tasks", type=Path, default=HERE / "tasks.json")
    parser.add_argument("--splits", type=Path, default=HERE / "splits.json")
    args = parser.parse_args(argv)
    try:
        tasks = json.loads(args.tasks.read_text(encoding="utf-8"))
        splits = json.loads(args.splits.read_text(encoding="utf-8"))
        runs, links = _inputs(args, tasks, splits)
        notes = _notes(args.notes)
    except (ValueError, OSError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(runs, args.record, notes, links), encoding="utf-8")
    print(f"wrote {args.out} from {sum(len(run.rows) for run in runs)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
