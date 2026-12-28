#!/usr/bin/env python3
"""Watch-issue filing for `model_watch.py` (issue #8325): list, claim, edit, and file by title.

Exit codes (AGENTS.md): this module has no entry point; `model_watch.py` owns them.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from model_watch_registry import EXIT_EXTERNAL, WatchError, parse_json
from model_watch_report import md_code, render_model
from model_watch_values import tail_text

if TYPE_CHECKING:
    from pathlib import Path

    from model_watch_report import ModelEntry
    from model_watch_values import RunCmd

ISSUE_LABEL = "model-release-benchmark"
ISSUE_TITLE_PREFIX = "Model release benchmarks: "
GH_TIMEOUT_S = 120
ISSUE_LIST_LIMIT = 1000
#: The titles `.github/scripts/set_item_milestone.py` treats as semantic versions.
SEMVER_RE = re.compile(r"^v?\d+\.\d+\.\d+$")
MILESTONE_LIMIT = 100
NO_MILESTONE = "issues were created without a milestone"


class GitHubIssues:
    """One watch issue per new model, found by label and exact title."""

    def __init__(self, run_cmd: RunCmd, repo: str | None, run_url: str = "") -> None:
        """Bind the command runner, an optional `owner/name`, and the workflow run URL."""
        self._run = run_cmd
        self._run_url = run_url
        self._link = run_link(run_url)
        self._repo_name = repo
        self._looked_up = False
        self._milestone = ""
        self._note = ""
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

    def _lookup_milestone(self) -> None:
        """Find the latest open semantic version milestone, as `get_latest_semantic_milestone` does.

        A failed or empty lookup leaves the milestone empty and sets the note,
        so issues are still created.
        """
        self._looked_up = True
        slug = self._repo_name or "{owner}/{repo}"
        endpoint = f"repos/{slug}/milestones?state=open&per_page={MILESTONE_LIMIT}"
        argv = ["gh", "api", endpoint, "--paginate", "--jq", ".[].title"]
        result = self._run(argv, GH_TIMEOUT_S)
        if result.returncode != 0:
            self._note = f"{NO_MILESTONE}: lookup failed: {tail_text(result.stderr)}"
            return
        found = [t.strip() for t in result.stdout.splitlines() if SEMVER_RE.match(t.strip())]
        if not found:
            self._note = (
                "issues were created without a milestone: no open semantic version milestone"
            )
            return
        self._milestone = max(found, key=_semver_tuple)

    def milestone_note(self) -> str:
        """Say why issues were created without a milestone.

        Returns:
            The reason, or "" when a milestone was set or no issue was created.
        """
        return self._note

    def _create(self, model_id: str, body_path: Path) -> str:
        if not self._looked_up:
            self._lookup_milestone()
        milestone = ["--milestone", self._milestone] if self._milestone else []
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
            *milestone,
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
            f"fix the cause and re-run with `{rerun_command(model_id)}`.\n{self._link}",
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
            f"Fix the cause, then re-run with `{rerun_command(model_id)}`.\n{self._link}",
            encoding="utf-8",
        )
        self._gh("issue", "edit", url, "--body-file", str(body))

    def note_edit_failed(self, model_id: str, url: str, out_dir: Path, error: str) -> None:
        """Replace a claim's body after the run finished but the report edit failed.

        The notice gives no re-run advice: the paid run is done. It goes to its
        own file, so the rendered report in `issue-<model>.md` stays in the artifact.
        """
        body = out_dir / f"issue-{model_id}-notice.md"
        body.write_text(
            "The live re-run finished, but replacing this issue's body with the report failed.\n"
            "The result is in the job summary and in the model-watch artifact of the run.\n"
            f"Do not re-run: the paid run is done. Error: {md_code(error)}\n{self._link}",
            encoding="utf-8",
        )
        self._gh("issue", "edit", url, "--body-file", str(body))

    def finalize(self, model: ModelEntry, url: str, out_dir: Path, checked_at: str) -> None:
        """Replace a claim issue's body with the final report."""
        body = out_dir / f"issue-{model['model']}.md"
        body.write_text(_issue_body(model, checked_at, self._run_url), encoding="utf-8")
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
        body.write_text(_issue_body(model, checked_at, self._run_url), encoding="utf-8")
        self.file(model, body)
        return True


def rerun_command(model_id: str) -> str:
    """Name the hand re-run for one model, on the transport that needs no API key.

    Returns:
        The command line.
    """
    command = f"python3 scripts/eval/model_watch.py check --model {model_id} --live"
    return f"EVAL_PROVIDER=claude-cli {command}"


def audit_command(model_id: str) -> str:
    """Name the difficulty audit for one model (issue #8334).

    Returns:
        The command line. `<dir>` is the reader's choice, and the ceiling is a hard cap.
    """
    script = "python3 scripts/eval/difficulty_audit.py run"
    return f"{script} --model {model_id} --out <dir> --max-cost-usd 130"


def _semver_tuple(title: str) -> tuple[int, ...]:
    return tuple(int(part) for part in title.removeprefix("v").split("."))


def run_link(run_url: str) -> str:
    """Name the workflow run in an issue body.

    Returns:
        The "Workflow run" line with its newline, or "" when there is no URL.
    """
    return f"Workflow run: {run_url}\n" if run_url else ""


def _issue_body(model: ModelEntry, checked_at: str, run_url: str) -> str:
    banner = ""
    if any(row["status"] == "FAILED" for row in model["corpora"]):
        command = rerun_command(model["model"])
        banner = f"One or more corpora FAILED. Fix the cause, then re-run with `{command}`.\n\n"
    link = run_link(run_url)
    return (
        f"{banner}{render_model(model)}\n\n"
        f"Found by `scripts/eval/model_watch.py check` at {checked_at}.\n{link}"
        "Registry and opt out: `evals/model-watch/registry.json`.\n\n"
        "If this is now the best model, repeat the difficulty audit: "
        f"`{audit_command(model['model'])}`. Steps: `evals/difficulty-audit/README.md`.\n"
    )
