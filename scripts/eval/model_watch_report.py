#!/usr/bin/env python3
"""Report rendering for `model_watch.py` (issue #8325).

Run directly to re-render a saved report as Markdown:
    python3 scripts/eval/model_watch_report.py <out-dir>/report.json

Exit codes (AGENTS.md): 0 ok, 2 config (the report file is unreadable).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NotRequired, Required, TypedDict

from model_watch_registry import EXIT_CONFIG, WatchError, parse_json
from model_watch_values import NOT_RECORDED, tail_text

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence


SUMMARY_ENV = "GITHUB_STEP_SUMMARY"
NOISE_LINE = "Each live row is one run with no noise floor."


class MetricDiff(TypedDict):
    """One headline metric: the saved value, the re-run value, and the change."""

    metric: str
    baseline: float | None
    new: float | None
    delta: float | None


class CorpusRow(TypedDict, total=False):
    """One corpus's outcome for one new model. Only the first three keys always exist."""

    corpus: Required[str]
    baseline: Required[str]
    status: Required[str]
    planned_calls: int
    reason: str
    diff: list[MetricDiff]
    baseline_transport: str
    transport: str
    elapsed_s: int


class ModelEntry(TypedDict):
    """One new model and the row for each enrolled corpus."""

    provider: str
    model: str
    name: str
    release_date: str
    issue: str
    corpora: list[CorpusRow]
    issue_error: NotRequired[str]
    claim_url: NotRequired[str]
    fidelity: NotRequired[str]


class ProviderCount(TypedDict):
    """How many catalog ids one pinned provider had, and how many were in its family."""

    provider: str
    catalog_ids: int
    matched: int


class Report(TypedDict):
    """The `report.json` shape."""

    checked_at: str
    catalog: str
    live: bool
    providers: list[ProviderCount]
    new_models: list[ModelEntry]
    error: NotRequired[str]
    run_url: NotRequired[str]
    notes: NotRequired[list[str]]


def _fmt(value: float | None) -> str:
    return f"{value:.4f}" if value is not None else "n/a"


def md_code(text: str) -> str:
    """Put child-derived text in one Markdown code span.

    Whitespace collapses to one line and the text keeps its last `TAIL_CHARS`
    characters. Backticks become apostrophes and pipes are escaped, so the
    text cannot close the span, break the table cell, or mention anyone.

    Returns:
        The code span, or "" for empty text.
    """
    one_line = tail_text(text)
    return f"`{one_line.replace('`', chr(39)).replace('|', chr(92) + '|')}`" if one_line else ""


def _transport_note(row: CorpusRow) -> list[str]:
    if "transport" not in row:
        return []
    recorded = row["baseline_transport"]
    note = f"transport: baseline {recorded}, run {row['transport']}"
    if recorded == NOT_RECORDED:
        verdict = "baseline transport not recorded"
    elif recorded != row["transport"]:
        verdict = "transport differs from baseline: delta is not a model-only change"
    else:
        return [note]
    return [note, verdict]


def _detail(row: CorpusRow) -> str:
    diff = "; ".join(
        f"{d['metric']} {_fmt(d['baseline'])} -> {_fmt(d['new'])} ({_fmt(d['delta'])})"
        for d in row.get("diff") or []
    )
    elapsed = f"took {row['elapsed_s']}s" if "elapsed_s" in row else ""
    parts = [diff, row.get("reason", ""), elapsed, *_transport_note(row)]
    return ". ".join(part for part in parts if part)


def progress_line(model: str, row: CorpusRow) -> str:
    """Build the one-line stderr progress record for a finished corpus row.

    Returns:
        The line, built only from values the row already holds (the caller redacted them).
    """
    return f"model-watch: {model} {row['corpus']} {row['status']}: {tail_text(_detail(row))}"


def run_url(environ: Mapping[str, str]) -> str:
    """Build the workflow run URL from the Actions environment.

    Returns:
        The URL, or "" when any of the three variables is unset or empty.
    """
    server = environ.get("GITHUB_SERVER_URL", "").rstrip("/")
    repo, run_id = environ.get("GITHUB_REPOSITORY", ""), environ.get("GITHUB_RUN_ID", "")
    return f"{server}/{repo}/actions/runs/{run_id}" if server and repo and run_id else ""


def render_model(model: ModelEntry) -> str:
    """Render one new model as Markdown.

    Returns:
        A heading and one table row per corpus, with each metric diff.
    """
    rows = model["corpora"]
    lines = [
        f"## {model['model']} ({model['provider']}, released {model['release_date']})",
        "",
        "| Corpus | Status | Planned calls | Detail |",
        "|---|---|---|---|",
    ]
    for row in rows:
        planned = row.get("planned_calls", "n/a")
        detail = md_code(_detail(row))
        lines.append(f"| `{row['corpus']}` | {row['status']} | {planned} | {detail} |")
    if any(row["status"] == "SMOKE" for row in rows):
        lines += ["", "SMOKE rows ran a corpus subset. They prove the path, not the score."]
    if any("transport" in row for row in rows):
        lines += ["", NOISE_LINE]
    if "fidelity" in model:
        lines += ["", f"Recorded behavior: {md_code(model['fidelity'])}"]
    if "issue_error" in model:
        lines += ["", f"Issue update failed: {md_code(model['issue_error'])}"]
    return "\n".join(lines)


def _catalog_line(report: Report) -> str:
    counts = "; ".join(
        f"{p['provider']}: {p['matched']} of {p['catalog_ids']} ids in a pinned family"
        for p in report.get("providers") or []
    )
    return f"Catalog: {report['catalog']}" + (f" ({counts})" if counts else "")


def render_report(report: Report) -> str:
    """Render the whole pass as Markdown.

    Returns:
        The report text, ending in a newline.
    """
    head = [f"# Model release benchmarks, {report['checked_at']}", "", _catalog_line(report), ""]
    for note in report.get("notes") or []:
        head += [f"Note: {note}", ""]
    if report.get("run_url"):
        head += [f"Run: {report['run_url']}", ""]
    if "error" in report:
        head += [f"Run stopped: {md_code(report['error'])}", ""]
    elif not report["new_models"]:
        return "\n".join([*head, "No new model in a pinned family."]) + "\n"
    sections = [render_model(m) for m in report["new_models"]]
    return "\n".join(head) + "\n" + "\n\n".join(sections) + ("\n" if sections else "")


def make_out_dir(out_dir: Path) -> None:
    """Create the output directory.

    Raises:
        WatchError: The path exists as a file or cannot be created (exit code 2).
    """
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        msg = f"cannot use --out-dir {out_dir}: {exc}"
        raise WatchError(msg, EXIT_CONFIG) from exc


def write_outputs(report: Report, out_dir: Path, environ: Mapping[str, str]) -> None:
    """Write report.json and report.md, and append the report to the job summary.

    Raises:
        WatchError: report.json or report.md cannot be written (exit code 2).
    """
    markdown = render_report(report)
    try:
        make_out_dir(out_dir)
        payload = json.dumps(report, indent=2) + "\n"
        (out_dir / "report.json").write_text(payload, encoding="utf-8")
        (out_dir / "report.md").write_text(markdown, encoding="utf-8")
    except OSError as exc:
        msg = f"cannot write the report to {out_dir}: {exc}"
        raise WatchError(msg, EXIT_CONFIG) from exc
    if summary := environ.get(SUMMARY_ENV):
        try:
            with Path(summary).open("a", encoding="utf-8") as handle:
                handle.write(markdown)
        except OSError as exc:
            print(f"model-watch: job summary append failed: {exc}", file=sys.stderr)


def main(argv: Sequence[str] | None = None) -> int:
    """Print one saved report as Markdown.

    Returns:
        0 on success, 2 when the report cannot be read.
    """
    args = list(argv if argv is not None else sys.argv[1:])
    if len(args) != 1:
        print("usage: model_watch_report.py <report.json>", file=sys.stderr)
        return 2
    try:
        report = parse_json(Path(args[0]).read_text(encoding="utf-8"))
        text = render_report(report)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"ERROR: cannot render {args[0]}: {exc}", file=sys.stderr)
        return 2
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
