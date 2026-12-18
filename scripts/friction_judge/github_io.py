"""GitHub reads and writes through the github skill scripts (no raw ``gh``)."""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from scripts.friction_judge.findings import scrub_home

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = REPO_ROOT / ".claude" / "skills" / "github" / "scripts"
TIMEOUT_SECONDS = 300


class GitHubError(RuntimeError):
    """A github skill script failed or returned an unsuccessful envelope."""


class LabelError(GitHubError):
    """The issue exists, but its labels did not apply. ``number`` names the issue."""

    def __init__(self, number: int, message: str) -> None:
        super().__init__(message)
        self.number = number


def _scrubbed(body_file: Path) -> Path:
    """Remove user home directories from a body file before it leaves the machine."""
    text = body_file.read_text(encoding="utf-8")
    clean = scrub_home(text)
    if clean != text:
        body_file.write_text(clean, encoding="utf-8")
    return body_file


Runner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]


def _default_runner(argv: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(argv),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=TIMEOUT_SECONDS,
        check=False,
        cwd=REPO_ROOT,
    )


class GitHub:
    """Call one github skill script per operation and return its ``Data``."""

    def __init__(self, owner: str, repo: str, runner: Runner | None = None) -> None:
        self.owner = owner
        self.repo = repo
        self._run = runner or _default_runner

    def call(self, script: str, *args: str) -> dict[str, Any]:
        argv = [sys.executable, str(SCRIPTS / script), "--owner", self.owner, "--repo", self.repo]
        argv += [*args, "--output-format", "json"]
        result = self._run(argv)
        try:
            envelope = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            detail = (result.stderr or result.stdout).strip()[-400:]
            raise GitHubError(f"{script} exited {result.returncode}: {detail}") from exc
        if result.returncode != 0 or not envelope.get("Success", False):
            raise GitHubError(f"{script} exited {result.returncode}: {envelope.get('Error')}")
        data = envelope.get("Data")
        if not isinstance(data, dict):
            raise GitHubError(f"{script} returned no Data object")
        return data

    def list_issues(
        self, *, label: str | None = None, search: str | None = None, state: str = "open"
    ) -> list[dict[str, Any]]:
        args = ["--state", state, "--limit", "1000"]
        if label:
            args += ["--label", label]
        if search:
            args += ["--search", search]
        return list(self.call("issue/list_issues.py", *args)["issues"])

    def issue_body(self, number: int) -> str:
        return str(
            self.call("issue/get_issue_context.py", "--issue", str(number)).get("body") or ""
        )

    def issue_state(self, number: int) -> str:
        data = self.call("issue/get_issue_context.py", "--issue", str(number))
        return str(data.get("state") or "").upper()

    def issue_comments(self, number: int) -> list[dict[str, Any]]:
        data = self.call("issue/get_issue_comments.py", "--issue", str(number))
        return list(data["comments"])

    def new_issue(
        self, *, title: str, body_file: Path, labels: Sequence[str], blocked_by: str, signal: str
    ) -> dict[str, Any]:
        """Create the issue, then apply ``labels``. A missing label is created.

        ``new_issue.py`` fails when a label does not exist yet, after the issue
        exists. ``set_issue_labels.py`` creates missing labels, so the first
        cycle in a repository works.

        Raises:
            LabelError: The issue exists but the labels did not apply.
            GitHubError: The issue was not created.
        """
        created = dict(
            self.call(
                "issue/new_issue.py",
                "--title",
                scrub_home(title),
                "--body-file",
                str(_scrubbed(body_file)),
                "--source",
                "agent",
                "--blocked-by",
                scrub_home(blocked_by),
                "--signal",
                scrub_home(signal),
            )
        )
        number = int(created["number"])
        if labels:
            try:
                self.call("issue/set_issue_labels.py", "--issue", str(number), "--labels", *labels)
            except GitHubError as exc:
                raise LabelError(number, f"issue #{number} exists without labels: {exc}") from exc
        return created

    def comment(self, number: int, body_file: Path) -> dict[str, Any]:
        return dict(
            self.call(
                "issue/post_issue_comment.py",
                "--issue",
                str(number),
                "--body-file",
                str(_scrubbed(body_file)),
            )
        )

    def workflow_runs(
        self, *, branch: str, status: str, workflow: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        args = ["--branch", branch, "--status", status, "--limit", str(limit)]
        if workflow:
            args += ["--workflow", workflow]
        return list(self.call("actions/get_workflow_runs.py", *args)["runs"])
