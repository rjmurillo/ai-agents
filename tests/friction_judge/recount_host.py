"""A host with transcripts, a workflow history, and a fake GitHub, for the recount tests."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from operator import itemgetter
from typing import TYPE_CHECKING, override

from scripts.factory import loop_queue
from scripts.friction_judge import cycle, recount, recurrence, sources, transcripts
from scripts.friction_judge.filing_gate import check_body
from scripts.friction_judge.findings import issue_body, write_findings
from scripts.friction_judge.sources import iso_z
from tests.friction_judge.fake_github import CONFIG, FakeGitHub, recurrence_state
from tests.friction_judge.pattern_judge import LOOP
from tests.lib.expectations import expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.findings import Finding
    from scripts.friction_judge.schema import FilingPlan, MergeReport, RunRow, ScanMeta

BOOM = "boom happened"
KEY = transcripts.finding_key(transcripts.failure_key("Read", BOOM, None) or "")
WORKFLOW = ".github/workflows/pytest.yml"
RED = "actions:red:github-workflows-pytest-yml"
DAY = datetime(2026, 12, 7, tzinfo=UTC)
CYCLE_START, NOW = "2026-12-19T12:00:00Z", "2026-12-20T00:00:00Z"
OPEN_ISSUE = 40


class Host:
    """A host with agent transcripts, a workflow history, and a fake GitHub."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.folder = root / "claude" / "projects" / "-src-ai-agents"
        self.folder.mkdir(parents=True)
        self.env = {CONFIG["sources"]["transcripts"]["root_env"]: str(root / "claude")}
        self.gh = RunsGitHub()

    def session(self, name: str, moment: datetime, *, failed: bool, error: str = BOOM) -> None:
        stamp = moment.strftime("%Y-%m-%dT%H:%M:%S.000Z")
        call = {"type": "tool_use", "id": name, "name": "Read", "input": {"file_path": "x"}}
        result = {
            "type": "tool_result",
            "tool_use_id": name,
            "is_error": failed,
            "content": error if failed else "ok",
        }
        rows = [
            {"type": "assistant", "timestamp": stamp, "message": {"id": name, "content": [call]}},
            {"type": "user", "timestamp": stamp, "message": {"content": [result]}},
        ]
        with (self.folder / f"{name}.jsonl").open("a", encoding="utf-8") as handle:
            handle.writelines(json.dumps(row) + "\n" for row in rows)

    def sessions(self, prefix: str, start: datetime, marks: str) -> None:
        # One session an hour. An ``x`` shows the failure and a dot does not.
        for index, mark in enumerate(marks):
            moment = start + timedelta(hours=index)
            self.session(f"{prefix}{index:02}", moment, failed=mark == "x")

    def sessions_without_reply(self, prefix: str, start: datetime, count: int) -> None:
        stamp = iso_z(start + timedelta(hours=1))
        row = {"type": "user", "timestamp": stamp, "message": {"content": "start"}}
        for index in range(count):
            path = self.folder / f"{prefix}{index}.jsonl"
            path.write_text(json.dumps(row) + "\n", encoding="utf-8")

    def found(self, start: str = CYCLE_START) -> list[Finding]:
        window = datetime.fromisoformat(start), datetime.fromisoformat(NOW)
        hits = sources.read_transcripts(CONFIG, self.env, *window).findings
        return [*hits, *sources.read_actions(CONFIG, self.gh, *window).findings]

    def file(
        self,
        found: list[Finding],
        restarts: dict[str, str] | None = None,
        *,
        dry_run: bool = False,
        with_transcripts: bool = True,
    ) -> FilingPlan:
        run_dir = self.root / f"run-{len(list(self.root.iterdir()))}"
        run_dir.mkdir()
        meta: ScanMeta = {
            "window_start": CYCLE_START,
            "window_end": NOW,
            "cadence_minutes": 360,
            "ledger_issue": None,
            "sources": {"hub": "ok", "actions": "ok", "transcripts": "ok"},
            "sessions_read": 0,
        }
        write_findings(run_dir / "findings.json", found, meta)
        recurrence.write_state(run_dir, {**recurrence_state(), "restarts": restarts or {}})
        return cycle.file_findings(
            CONFIG,
            self.gh,
            run_dir,
            dry_run=dry_run,
            duplicates={},
            file_anyway=set(),
            env=self.env if with_transcripts else {},
        )

    def open_issue(self, finding: Finding, author: str = CONFIG["repo"]["owner"]) -> str:
        body = issue_body(finding, (CYCLE_START, NOW))
        self.gh.issues[OPEN_ISSUE] = {
            "title": "t",
            "labels": ["friction"],
            "body": body,
            "author": author,
        }
        return body

    def status(self, number: int = OPEN_ISSUE) -> tuple[int | None, int | None, str]:
        body = self.gh.issues[number]["body"]
        expect_equal(check_body(body).errors, [])
        parsed = loop_queue.parse_finding(body, LOOP["judge_format"])
        state = loop_queue.issue_status({"body": body}, parsed, LOOP)
        return parsed.failed_runs, parsed.total_runs, state

    def compare(self, key: str, merged_at: datetime, now: str = NOW) -> MergeReport:
        host = recount.Host(CONFIG, self.gh, self.env)
        return recount.compare(host, datetime.fromisoformat(now), key, iso_z(merged_at))


class RunsGitHub(FakeGitHub):
    """A fake GitHub that also answers with the runs of one workflow, newest first."""

    def __init__(self) -> None:
        super().__init__()
        self.runs: list[RunRow] = []

    def rerun(self, positions: slice, moment: datetime) -> None:
        # A rerun keeps the run and moves its completion time.
        self.runs[positions] = [{**r, "updated_at": iso_z(moment)} for r in self.runs[positions]]

    def add_runs(self, start: datetime, marks: str, minutes: int = 10) -> None:
        for index, mark in enumerate(marks):
            created = start + timedelta(hours=index)
            self.runs.append(
                {
                    "id": len(self.runs),
                    "name": "Python Tests",
                    "workflow": "Python Tests",
                    "workflow_path": WORKFLOW,
                    "event": "push",
                    "conclusion": "failure" if mark == "x" else "success",
                    "created_at": iso_z(created),
                    "updated_at": iso_z(created + timedelta(minutes=minutes)),
                }
            )

    @override
    def workflow_runs(
        self,
        *,
        branch: str,
        status: str,
        workflow: str | None = None,
        limit: int = 100,
        page: int = 1,
    ) -> list[RunRow]:
        rows = [r for r in self.runs if status in {"completed", r["conclusion"]}]
        rows.sort(key=itemgetter("created_at"), reverse=True)
        return rows[(page - 1) * limit : page * limit]
