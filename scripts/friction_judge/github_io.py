"""GitHub reads and writes through the github skill scripts (no raw ``gh``)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, Protocol, TypeAlias

from scripts.friction_judge.findings import scrub_home
from scripts.github_core.api import is_rate_limit_refusal
from scripts.validation.subprocess_runner import _run_subprocess

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from scripts.friction_judge.schema import CommentRow, Envelope, IssueRow, RunRow, ScriptData

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = REPO_ROOT / ".claude" / "skills" / "github" / "scripts"
TIMEOUT_SECONDS = 300


class GitHubError(RuntimeError):
    """A github skill script failed or returned an unsuccessful envelope.

    ``exit_code`` is the script's exit code (ADR-035: 3 external, 4 auth), or
    None when the error did not come from a script run.
    """

    def __init__(
        self,
        message: str,
        *,
        script: str = "",
        data: ScriptData | None = None,
        exit_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.script = script
        self.exit_code = exit_code
        self.data: ScriptData = data or {}


class LabelError(GitHubError):
    """The issue exists, but its labels did not apply. ``number`` names the issue."""

    def __init__(self, number: int, message: str) -> None:
        super().__init__(message)
        self.number = number


class ProcessResult(Protocol):
    """What a runner returns: the exit code and both output streams as text."""

    @property
    def returncode(self) -> int: ...

    @property
    def stdout(self) -> str: ...

    @property
    def stderr(self) -> str: ...


class _Completed(NamedTuple):
    returncode: int
    stdout: str
    stderr: str


Runner: TypeAlias = "Callable[[Sequence[str]], ProcessResult]"


def token_denied(detail: str) -> bool:
    """Tell whether GitHub refused what the token may do, and not how often it asks.

    Returns:
        True for a personal access token denial that is not a rate limit.
    """
    denied = "resource not accessible by personal access token" in detail.lower()
    return denied and not is_rate_limit_refusal(detail)


def identity_marker(text: str) -> str | None:
    """The first judge marker line in an issue body: a friction-key or the ledger marker.

    Returns:
        The stripped marker line, or None when the body has none.
    """
    lines = (line.strip() for line in text.splitlines())
    return next((s for s in lines if s.startswith("<!-- friction-") and s.endswith(" -->")), None)


def _scrubbed(body_file: Path) -> Path:
    # Remove user home directories from a body file before it leaves the machine.
    text = body_file.read_text(encoding="utf-8")
    clean = scrub_home(text)
    if clean != text:
        body_file.write_text(clean, encoding="utf-8")
    return body_file


def _default_runner(argv: Sequence[str]) -> ProcessResult:
    # A timeout returns exit code -1 with the timeout marker in stderr, so ``call`` reports it.
    code, stdout, stderr = _run_subprocess(list(argv), timeout=TIMEOUT_SECONDS, cwd=REPO_ROOT)
    return _Completed(code, stdout, stderr)


class GitHub:
    """Call one github skill script per operation and return its ``Data``.

    ``milestone`` is the milestone every issue this client creates carries. A
    caller that files an issue cannot forget it, and ``new_issue.py`` checks the
    title before it creates anything, so a bad milestone creates no issue.
    """

    def __init__(
        self,
        owner: str,
        repo: str,
        runner: Runner | None = None,
        milestone: str | None = None,
    ) -> None:
        self.owner = owner
        self.repo = repo
        self.milestone = milestone
        self._run = runner or _default_runner

    def call(self, script: str, *args: str) -> ScriptData:
        """Run one github skill script and read its envelope.

        Returns:
            The ``Data`` object of the envelope.

        Raises:
            GitHubError: The script printed no JSON, reported failure, or returned no ``Data``.
        """
        argv = [sys.executable, str(SCRIPTS / script), "--owner", self.owner, "--repo", self.repo]
        argv += [*args, "--output-format", "json"]
        result = self._run(argv)
        try:
            envelope: Envelope = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            detail = (result.stderr or result.stdout).strip()[-400:]
            message = f"{script} exited {result.returncode}: {detail}"
            raise GitHubError(message, script=script, exit_code=result.returncode) from exc
        if result.returncode != 0 or not envelope.get("Success", False):
            message = f"{script} exited {result.returncode}: {envelope.get('Error')}"
            failed = envelope.get("Data")
            raise GitHubError(
                message,
                script=script,
                data=failed if isinstance(failed, dict) else None,
                exit_code=result.returncode,
            )
        data = envelope.get("Data")
        if isinstance(data, dict):
            return data
        message = f"{script} returned no Data object"
        raise GitHubError(message, script=script)

    def list_issues(
        self, *, label: str | None = None, search: str | None = None, state: str = "open"
    ) -> list[IssueRow]:
        args = ["--state", state, "--limit", "1000"]
        if label:
            args += ["--label", label]
        if search:
            args += ["--search", search]
        return list(self.call("issue/list_issues.py", *args)["issues"])

    def issue_context(self, number: int) -> ScriptData:
        """Read the metadata and body of an issue.

        Returns:
            The issue context from the GitHub skill.
        """
        return self.call("issue/get_issue_context.py", "--issue", str(number))

    def issue_body(self, number: int) -> str:
        return str(self.issue_context(number).get("body") or "")

    def issue_state(self, number: int) -> str:
        data = self.issue_context(number)
        return str(data.get("state") or "").upper()

    def issue_comments(self, number: int) -> list[CommentRow]:
        data = self.call("issue/get_issue_comments.py", "--issue", str(number))
        return list(data["comments"])

    def new_issue(
        self, *, title: str, body_file: Path, labels: Sequence[str], blocked_by: str, signal: str
    ) -> ScriptData:
        """Create the issue, then apply ``labels``. A missing label is created.

        ``new_issue.py`` fails when a label does not exist yet, after the issue
        exists. ``set_issue_labels.py`` creates missing labels, so the first
        cycle in a repository works.

        When the create times out, ``new_issue.py`` can name an issue with the
        same title that appeared meanwhile. A title is not an identity, so the
        candidate is used only when its body carries the ``identity_marker``
        of ``body_file``.

        Returns:
            The ``Data`` of ``new_issue.py``, which carries the issue number.

        Raises:
            LabelError: The issue exists but the labels did not apply:
                ``set_labels`` failed, ``new_issue.py`` failed after it created the
                issue (its envelope carries ``Data.issue_number``), or the create
                timed out and the candidate carries the marker or its body could
                not be read. A retry passes the number to ``label_owned``.
            GitHubError: No issue was created, or a timeout candidate does not
                carry the marker and so cannot be shown to be this issue.
        """
        scrubbed = _scrubbed(body_file)
        milestone_args = [f"--milestone={self.milestone}"] if self.milestone else []
        try:
            created = self.call(
                "issue/new_issue.py",
                "--title",
                scrub_home(title),
                "--body-file",
                str(scrubbed),
                "--source",
                "agent",
                "--blocked-by",
                scrub_home(blocked_by),
                "--signal",
                scrub_home(signal),
                *milestone_args,
            )
        except GitHubError as exc:
            created_number = str(exc.data.get("issue_number", ""))
            if created_number.isdigit():
                # new_issue.py created this issue, then a later step failed. The number is
                # authoritative, so no marker check is needed. The retry labels it.
                message = f"issue #{created_number} exists without labels: {exc}"
                raise LabelError(int(created_number), message) from exc
            candidate = exc.data.get("existing_issue")
            if not (candidate and str(candidate.get("number", "")).isdigit()):
                raise
            number = int(candidate["number"])
            marker = identity_marker(scrubbed.read_text(encoding="utf-8"))
            try:
                owned = marker is not None and marker in self.issue_body(number)
            except GitHubError as read_exc:
                # Keep the number. The retry checks the marker before it labels.
                message = f"issue #{number} may be this issue; its body is unread: {read_exc}"
                raise LabelError(number, message) from exc
            if not owned:
                message = (
                    f"{exc}; candidate issue #{number} has the same title but not this "
                    "issue's marker, so it is not reused. Check it before a retry."
                )
                raise GitHubError(message, script=exc.script) from exc
            message = f"issue #{number} exists without labels: {exc}"
            raise LabelError(number, message) from exc
        if labels:
            self.set_labels(int(created["number"]), labels)
        return created

    def label_owned(self, number: int, marker: str, labels: Sequence[str]) -> None:
        """Label an issue an earlier pass created, after checking it carries ``marker``.

        A retry uses this for an issue number it kept: a timeout candidate can
        be unverified, and labeling an unrelated issue would mark it as filed.

        Raises:
            GitHubError: The issue body does not carry ``marker``.
        """
        if marker not in self.issue_body(number):
            message = f"issue #{number} does not carry {marker}; it is not labeled or reused"
            raise GitHubError(message)
        self.set_labels(number, labels)

    def set_labels(self, number: int, labels: Sequence[str]) -> None:
        """Apply ``labels`` to an existing issue. A missing label is created.

        The first label puts the issue in the factory queue, so it goes last, in its own
        call. ``set_issue_labels.py`` goes on after a label fails, so one call could queue
        an issue without its ``friction:unmeasured`` label.

        Raises:
            LabelError: The labels did not apply.
        """
        try:
            for batch in (labels[1:], labels[:1]):
                if batch:
                    self.call(
                        "issue/set_issue_labels.py", "--issue", str(number), "--labels", *batch
                    )
        except GitHubError as exc:
            message = f"issue #{number} exists without labels: {exc}"
            raise LabelError(number, message) from exc

    def edit_body(self, number: int, body_file: Path) -> ScriptData:
        """Replace the whole body of an issue.

        Returns:
            The ``Data`` of ``edit_issue_body.py``.
        """
        return self.call(
            "issue/edit_issue_body.py",
            "--issue",
            str(number),
            "--body-file",
            str(_scrubbed(body_file)),
        )

    def comment(self, number: int, body_file: Path) -> ScriptData:
        return self.call(
            "issue/post_issue_comment.py",
            "--issue",
            str(number),
            "--body-file",
            str(_scrubbed(body_file)),
        )

    def workflow_runs(
        self,
        *,
        branch: str,
        status: str,
        workflow: str | None = None,
        limit: int = 100,
        page: int = 1,
    ) -> list[RunRow]:
        args = ["--branch", branch, "--status", status, "--limit", str(limit), "--page", str(page)]
        if workflow:
            args += ["--workflow", workflow]
        return list(self.call("actions/get_workflow_runs.py", *args)["runs"])
