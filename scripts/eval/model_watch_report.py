#!/usr/bin/env python3
"""Report rendering and watch-issue filing for `model_watch.py` (issue #8325).

Run directly to re-render a saved report as Markdown:
    python3 scripts/eval/model_watch_report.py <out-dir>/report.json

Exit codes (AGENTS.md): 0 ok, 2 config (the report file is unreadable).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NotRequired, Required, TypedDict

from model_watch_registry import EXIT_EXTERNAL, WatchError, parse_json, tail_text

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from model_watch_registry import RunCmd

ISSUE_LABEL = "model-release-benchmark"
ISSUE_TITLE_PREFIX = "Model release benchmarks: "
GH_TIMEOUT_S = 120
ISSUE_LIST_LIMIT = 1000
SUMMARY_ENV = "GITHUB_STEP_SUMMARY"
NOT_RECORDED = "not recorded"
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
    parts = [diff, row.get("reason", ""), *_transport_note(row)]
    return ". ".join(part for part in parts if part)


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
    if "error" in report:
        head += [f"Run stopped: {md_code(report['error'])}", ""]
    elif not report["new_models"]:
        return "\n".join([*head, "No new model in a pinned family."]) + "\n"
    sections = [render_model(m) for m in report["new_models"]]
    return "\n".join(head) + "\n" + "\n\n".join(sections) + ("\n" if sections else "")


class GitHubIssues:
    """One watch issue per new model, found by label and exact title."""

    def __init__(self, run_cmd: RunCmd, repo: str | None) -> None:
        """Bind the command runner and an optional `owner/name`."""
        self._run = run_cmd
        self._repo = ["--repo", repo] if repo else []

    def _gh(self, *args: str) -> str:
        result = self._run(["gh", *args, *self._repo], GH_TIMEOUT_S)
        if result.returncode != 0:
            msg = f"gh {args[0]} {args[1]} exit {result.returncode}: {tail_text(result.stderr)}"
            raise WatchError(msg, EXIT_EXTERNAL)
        return str(result.stdout)

    def handled_models(self) -> set[str]:
        """List the model ids that already have a watch issue, open or closed.

        Returns:
            The model ids named by watch-issue titles.

        Raises:
            WatchError: gh printed something other than a list of titled issues, or the
                list is as long as the limit so older issues may be missing (exit code 3).
        """
        out = self._gh(
            "issue",
            "list",
            "--label",
            ISSUE_LABEL,
            "--state",
            "all",
            "--limit",
            str(ISSUE_LIST_LIMIT),
            "--json",
            "title",
        )
        try:
            titles = [item["title"] for item in parse_json(out)]
        except (ValueError, TypeError, KeyError) as exc:
            msg = f"gh issue list returned malformed JSON: {exc}"
            raise WatchError(msg, EXIT_EXTERNAL) from exc
        if len(titles) >= ISSUE_LIST_LIMIT:
            msg = f"watch issue list hit the {ISSUE_LIST_LIMIT} limit; dedupe is unsafe"
            raise WatchError(msg, EXIT_EXTERNAL)
        return {
            t.removeprefix(ISSUE_TITLE_PREFIX).strip()
            for t in titles
            if isinstance(t, str) and t.startswith(ISSUE_TITLE_PREFIX)
        }

    def _create(self, model_id: str, body_path: Path) -> str:
        about = "A pinned provider shipped a model; pinned corpora re-run against it"
        self._gh(
            "label", "create", ISSUE_LABEL, "--force", "--color", "5319e7", "--description", about
        )
        return self._gh(
            "issue",
            "create",
            "--title",
            f"{ISSUE_TITLE_PREFIX}{model_id}",
            "--body-file",
            str(body_path),
            "--label",
            ISSUE_LABEL,
        ).strip()

    def file(self, model: ModelEntry, body_path: Path) -> None:
        """Create the watch issue for one model, and the label on first use."""
        self._create(model["model"], body_path)

    def claim(self, model_id: str, out_dir: Path, started_at: str) -> str:
        """File the watch issue as a claim before the model's paid run starts.

        The claim has the final issue's title and label, so `handled_models`
        sees it and an overlapping run usually defers the model.

        Returns:
            The issue URL that `gh issue create` printed.

        Raises:
            WatchError: gh failed, or printed no issue URL (exit code 3).
        """
        body = out_dir / f"issue-{model_id}.md"
        body.write_text(
            f"The live re-run started at {started_at} and is in progress.\n"
            "This issue becomes the report when the run ends. If the job was killed,\n"
            f"fix the cause and re-run with `{rerun_command(model_id)}`.\n",
            encoding="utf-8",
        )
        url = self._create(model_id, body)
        if not url.startswith("https://"):
            msg = (
                f"gh issue create printed no issue URL for {model_id}; an issue may exist. "
                f"Check it, then re-run with `{rerun_command(model_id)}`"
            )
            raise WatchError(msg, EXIT_EXTERNAL)
        return url

    def stop_claim(self, model_id: str, url: str, out_dir: Path, error: str) -> None:
        """Replace a claim's body with the stop notice, the error, and the re-run command."""
        body = out_dir / f"issue-{model_id}.md"
        body.write_text(
            "The live re-run stopped before it finished.\n"
            f"Error: {md_code(error)}\n"
            f"Fix the cause, then re-run with `{rerun_command(model_id)}`.\n",
            encoding="utf-8",
        )
        self._gh("issue", "edit", url, "--body-file", str(body))

    def finalize(self, model: ModelEntry, url: str, out_dir: Path, checked_at: str) -> None:
        """Replace a claim issue's body with the final report."""
        body = out_dir / f"issue-{model['model']}.md"
        body.write_text(_issue_body(model, checked_at), encoding="utf-8")
        self._gh("issue", "edit", url, "--body-file", str(body))

    def file_if_new(self, model: ModelEntry, out_dir: Path, checked_at: str) -> bool:
        """File the watch issue unless one exists right now.

        The issue list is read again here, so an overlapping run that filed
        the same model since the pass began is seen and not duplicated.

        Returns:
            True when this call filed the issue, False when one already existed.
        """
        if model["model"] in self.handled_models():
            return False
        body = out_dir / f"issue-{model['model']}.md"
        body.write_text(_issue_body(model, checked_at), encoding="utf-8")
        self.file(model, body)
        return True


def rerun_command(model_id: str) -> str:
    """Name the hand re-run for one model.

    Returns:
        The command line.
    """
    return f"python3 scripts/eval/model_watch.py check --model {model_id} --live"


def _issue_body(model: ModelEntry, checked_at: str) -> str:
    banner = ""
    if any(row["status"] == "FAILED" for row in model["corpora"]):
        command = rerun_command(model["model"])
        banner = f"One or more corpora FAILED. Fix the cause, then re-run with `{command}`.\n\n"
    return (
        f"{banner}{render_model(model)}\n\n"
        f"Found by `scripts/eval/model_watch.py check` at {checked_at}.\n"
        "Registry and opt out: `evals/model-watch/registry.json`.\n"
    )


def write_outputs(report: Report, out_dir: Path, environ: Mapping[str, str]) -> None:
    """Write report.json and report.md, and append the report to the job summary."""
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown = render_report(report)
    (out_dir / "report.md").write_text(markdown, encoding="utf-8")
    if summary := environ.get(SUMMARY_ENV):
        with Path(summary).open("a", encoding="utf-8") as handle:
            handle.write(markdown)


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
