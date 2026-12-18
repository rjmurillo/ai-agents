"""Collectors: hub, Actions, and transcripts turn records into findings."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from scripts.friction_judge import actions, hub, transcripts
from scripts.friction_judge.findings import Cost, Finding, issue_body, issue_title


def _finding(**overrides: Any) -> Finding:
    values: dict[str, Any] = {
        "key": "hub:error:503:none:auth-unavailable",
        "friction_class": "model-provider",
        "title": "t",
        "source": "hub",
        "cost": Cost(unit="failed_requests", value=611),
        "root_cause": "cause",
        "counts": {"failed_requests": 611, "sessions": 564},
        "first_seen": "2026-12-15T10:40:28Z",
        "last_seen": "2026-12-18T02:19:28Z",
    }
    values.update(overrides)
    return Finding(**values)


class TestFinding:
    def test_bad_key_is_refused(self) -> None:
        with pytest.raises(ValueError, match="invalid finding key"):
            _finding(key="Bad Key")

    def test_bad_class_is_refused(self) -> None:
        with pytest.raises(ValueError, match="invalid friction class"):
            _finding(friction_class="human-human")

    @pytest.mark.parametrize(
        "path",
        ["/home/someone/src/x.py", "/Users/someone/src/x.py", "C:\\Users\\someone\\src\\x.py"],
    )
    def test_home_directories_do_not_reach_the_issue(self, path: str) -> None:
        finding = _finding(
            title=f"read {path} fails",
            root_cause=f"cause at {path}",
            search_terms=[path],
            ids=[f"file:{path}"],
        )
        text = " ".join([finding.title, finding.root_cause, *finding.search_terms, *finding.ids])
        assert "someone" not in text
        assert "~" in finding.title

    def test_text_without_a_home_directory_is_unchanged(self) -> None:
        assert _finding(title="/tmp/x.py fails").title == "/tmp/x.py fails"

    def test_ids_are_deduped_and_capped(self) -> None:
        assert _finding(ids=["a", "a", *[str(i) for i in range(30)]]).ids[:2] == ["a", "0"]
        assert len(_finding(ids=[str(i) for i in range(30)]).ids) == 20

    def test_round_trip(self) -> None:
        original = _finding(score={"score": 0.4})
        assert Finding.from_dict(json.loads(json.dumps(original.to_dict()))) == original

    def test_body_carries_marker_and_dated_counts(self) -> None:
        body = issue_body(
            _finding(cost=Cost(unit="excess_tokens", value=10, tokens=10)),
            ("2026-12-11T00:00:00Z", "2026-12-18T00:00:00Z"),
        )
        assert body.startswith("<!-- friction-key: hub:error:503:none:auth-unavailable -->")
        count_lines = [line for line in body.splitlines() if line.startswith("- ")]
        assert {line.split(" (")[0] for line in count_lines} == {
            "- 10 excess_tokens",
            "- 10 tokens",
            "- failed_requests: 611",
            "- sessions: 564",
        }
        assert all(
            line.endswith("(2026-12-15T10:40:28Z to 2026-12-18T02:19:28Z)") for line in count_lines
        )
        assert issue_title(_finding()) == "friction(model-provider): t"


class FakeQuery:
    def __init__(self, *answers: list[dict[str, object]]) -> None:
        self.answers = list(answers)
        self.sql: list[str] = []

    def __call__(self, sql: str) -> list[dict[str, object]]:
        self.sql.append(sql)
        return self.answers.pop(0)


START, END = "2026-12-11 00:00:00", "2026-12-18 00:00:00"


class TestHub:
    def test_error_cluster_becomes_provider_finding(self) -> None:
        query = FakeQuery(
            [
                {
                    "client_status": 503,
                    "status": 0,
                    "provider": "",
                    "msg_class": "auth_unavailable: no auth available",
                    "sample": "auth_unavailable: no auth available (credit balance is too low)",
                    "n": 611,
                    "sessions": 564,
                    "never_sent": 611,
                    "first": "2026-12-15 10:40:28.24",
                    "last": "2026-12-18 02:19:28.71",
                    "ids": ["s1", ""],
                    "models": ["claude-opus-5-5", ""],
                },
            ]
        )
        [finding] = hub.error_findings(query, START, END, 5)
        assert finding.key == "hub:error:503:none:auth-unavailable-no-auth-available"
        assert finding.cost == Cost(unit="failed_requests", value=611)
        assert "credit balance" in finding.root_cause
        assert finding.ids == ["s1"]
        assert finding.first_seen == "2026-12-15T10:40:28Z"
        assert "HAVING n >= 5" in query.sql[0]

    def test_error_class_is_redacted_before_it_reaches_an_issue(self) -> None:
        secret = "ghp_" + "c" * 36
        row = {
            "client_status": 401,
            "status": 401,
            "provider": "codex",
            "msg_class": f"bad token {secret}",
            "sample": "",
            "n": 9,
            "sessions": 1,
            "never_sent": 0,
            "first": START,
            "last": END,
            "ids": [],
            "models": [],
        }
        [finding] = hub.error_findings(FakeQuery([row]), START, END, 5)
        assert secret not in json.dumps(finding.to_dict())

    def test_bad_timestamp_never_reaches_sql(self) -> None:
        with pytest.raises(ValueError, match="bad timestamp"):
            hub.error_findings(FakeQuery(), "2026-12-11'; DROP", END, 5)

    def test_failover_finding(self) -> None:
        query = FakeQuery(
            [
                {
                    "provider": "codex",
                    "n": 13,
                    "retries": 13,
                    "sessions": 9,
                    "first": START,
                    "last": END,
                    "ids": ["a"],
                }
            ]
        )
        [finding] = hub.failover_findings(query, START, END, 10)
        assert finding.key == "hub:failover:codex"
        assert finding.cost.value == 13

    def test_spend_outliers_group_by_client_and_measure_excess_tokens(self) -> None:
        query = FakeQuery(
            [{"m": 1000, "n": 50}],
            [
                {
                    "session_id": "a",
                    "ua": "claude-cli/2.1 (t3-code)",
                    "req": 10,
                    "t": 300_000_000,
                    "first": START,
                    "last": END,
                },
                {
                    "session_id": "b",
                    "ua": "claude-cli/2.1 (t3-code)",
                    "req": 5,
                    "t": 200_000_000,
                    "first": START,
                    "last": END,
                },
                {
                    "session_id": "c",
                    "ua": "T3 Code/0.1",
                    "req": 5,
                    "t": 150_000_000,
                    "first": START,
                    "last": END,
                },
            ],
        )
        findings = hub.spend_findings(query, START, END, 1000, 100_000_000)
        by_key = {f.key: f for f in findings}
        claude = by_key["hub:spend-anomaly:claude-cli"]
        assert claude.cost.tokens == 300_000_000 + 200_000_000 - 2000
        assert claude.ids == ["a", "b"]
        assert "WHERE t > 100000000" in query.sql[1]

    def test_spend_with_no_sessions_returns_nothing(self) -> None:
        assert hub.spend_findings(FakeQuery([{"m": 0, "n": 0}]), START, END, 10, 1) == []

    def test_client_needs_https_url_and_password(self, tmp_path: Path) -> None:
        settings = {"url_env": "U", "password_env": "P", "password_file_env": "F"}
        with pytest.raises(hub.HubUnavailableError, match="https"):
            hub.client_from_env(settings, {"U": "http://x"})
        with pytest.raises(hub.HubUnavailableError, match="password"):
            hub.client_from_env(settings, {"U": "https://x"})
        secret = tmp_path / "pw"
        secret.write_text("s3\n", encoding="utf-8")
        client = hub.client_from_env(settings, {"U": "https://x/", "F": str(secret)})
        assert (client.url, client.password) == ("https://x", "s3")


def _run(
    i: int, conclusion: str, created: str, path: str = ".github/workflows/pytest.yml"
) -> dict[str, object]:
    return {
        "id": i,
        "name": "Python Tests",
        "workflow": "Python Tests",
        "workflow_path": path,
        "event": "push",
        "conclusion": conclusion,
        "created_at": created,
        "updated_at": created.replace(":00Z", ":30Z"),
    }


class TestActions:
    start = datetime(2026, 12, 11, tzinfo=UTC)
    end = datetime(2026, 12, 18, tzinfo=UTC)

    def test_red_workflow_is_a_finding(self) -> None:
        runs = [_run(i, "failure", f"2026-12-1{2 + i % 5}T00:{i:02d}:00Z") for i in range(4)]
        runs += [
            _run(9, "success", "2026-12-12T09:00:00Z"),
            _run(10, "failure", "2026-12-01T00:00:00Z"),
        ]
        [finding] = actions.red_workflow_findings(runs, self.start, self.end, 3, 0.25)
        assert finding.counts["failed_runs"] == 4
        assert finding.counts["completed_runs"] == 5
        assert finding.cost.value == 2.0
        assert "2026-12-12T09:00:00Z" in finding.root_cause

    def test_history_is_fetched_only_for_workflows_that_failed_enough(self) -> None:
        failed = [_run(i, "failure", "2026-12-12T00:00:00Z") for i in range(3)]
        failed += [_run(5, "failure", "2026-12-12T00:00:00Z", ".github/workflows/other.yml")]
        failed += [_run(6, "failure", "2026-12-01T00:00:00Z", ".github/workflows/other.yml")]
        failed += [
            _run(7 + i, "failure", "2026-12-12T00:00:00Z", "dynamic/dependabot/x") for i in range(3)
        ]
        asked: list[str] = []

        def history(path: str) -> list[dict[str, Any]]:
            asked.append(path)
            return [{"id": path}]

        runs = actions.runs_for_failing_workflows(failed, history, self.start, 3)
        assert asked == [".github/workflows/pytest.yml"]
        assert runs == [{"id": ".github/workflows/pytest.yml"}]

    def test_mostly_green_workflow_is_not_a_finding(self) -> None:
        runs = [_run(i, "success", "2026-12-12T00:00:00Z") for i in range(20)]
        runs += [_run(30 + i, "failure", "2026-12-12T00:00:00Z") for i in range(3)]
        assert actions.red_workflow_findings(runs, self.start, self.end, 3, 0.25) == []


def _write(path: Path, records: list[dict[str, object]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in records) + "\nnot json\n", encoding="utf-8")
    return path


def _failure(
    stamp: str, use_id: str, tool: str, error: str, command: str = "ls"
) -> list[dict[str, object]]:
    return [
        {
            "type": "assistant",
            "timestamp": stamp,
            "message": {
                "id": f"m{use_id}",
                "usage": {"input_tokens": 10, "output_tokens": 5},
                "content": [
                    {"type": "tool_use", "id": use_id, "name": tool, "input": {"command": command}}
                ],
            },
        },
        {
            "type": "user",
            "timestamp": stamp,
            "message": {
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": use_id,
                        "is_error": True,
                        "content": error,
                    }
                ]
            },
        },
    ]


class TestTranscripts:
    def test_failure_key_skips_exit_line_and_prefers_stop_line(self) -> None:
        assert (
            transcripts.failure_key("Bash", "Exit code 3\nHOST: github\nSTOP: push-failed", "x")
            == "bash|stop: push-failed"
        )
        assert (
            transcripts.failure_key("Bash", "Exit code 1\nfatal thing 42", "x")
            == "bash|fatal thing N"
        )

    def test_sandbox_exit_is_noise(self) -> None:
        assert (
            transcripts.failure_key("mcp__ctx__ctx_execute", "exit 1 \u00b7 318 B\nTraceback", None)
            is None
        )

    def test_schema_error_from_sandbox_tool_counts(self) -> None:
        assert transcripts.failure_key(
            "mcp__ctx__ctx_execute", 'ctx_execute: Unknown field "timeout".', None
        )

    def test_cluster_across_sessions(self, tmp_path: Path) -> None:
        root = tmp_path / "projects" / "-src-worktrees-ai-agents-t3-abcdef12-99"
        files = []
        for s in range(3):
            records = _failure(
                f"2026-12-12T00:0{s}:00.000Z",
                f"u{s}a",
                "Read",
                "PreToolUse:Read hook error: denied by policy",
            )
            records += _failure(
                f"2026-12-12T00:0{s}:30.000Z",
                f"u{s}b",
                "Read",
                "PreToolUse:Read hook error: denied by policy",
            )
            files.append(_write(root / f"s{s}.jsonl", records))
        _write(tmp_path / "projects" / "other-repo" / "x.jsonl", [])
        found = transcripts.transcript_files(
            tmp_path, ["ai-agents"], datetime(2026, 1, 1, tzinfo=UTC)
        )
        assert sorted(found) == sorted(files)
        findings, sessions = transcripts.tool_failure_findings(
            found, "2026-12-11T00:00:00", "2026-12-18T00:00:00", 3, 5
        )
        assert sessions == 3
        [finding] = findings
        assert finding.friction_class == "agent-requirements"
        assert finding.counts == {
            "failed_tool_calls": 6,
            "sessions": 3,
            "t3_threads": 1,
            "denials": 6,
        }
        assert "thread:abcdef12" in finding.ids

    def test_records_outside_window_do_not_count(self, tmp_path: Path) -> None:
        path = _write(tmp_path / "s.jsonl", _failure("2026-11-01T00:00:00Z", "u", "Read", "boom"))
        assert transcripts.tool_failure_findings(
            [path], "2026-12-11T00:00:00", "2026-12-18T00:00:00", 1, 1
        ) == ([], 0)

    def test_missing_root_or_project_is_unavailable(self, tmp_path: Path) -> None:
        with pytest.raises(transcripts.TranscriptsUnavailableError):
            transcripts.transcript_files(tmp_path, ["ai-agents"], datetime(2026, 1, 1, tzinfo=UTC))
        (tmp_path / "projects" / "other").mkdir(parents=True)
        with pytest.raises(transcripts.TranscriptsUnavailableError):
            transcripts.transcript_files(tmp_path, ["ai-agents"], datetime(2026, 1, 1, tzinfo=UTC))

    def test_tokens_count_each_message_once_and_include_subagents(self, tmp_path: Path) -> None:
        records = _failure("2026-12-12T00:00:00Z", "u1", "Read", "x")
        records.append(dict(records[0]))  # the same message id repeated on a second content block
        records += _failure("2026-12-13T00:00:00Z", "u2", "Read", "x")
        session = _write(tmp_path / "s.jsonl", records)
        _write(
            tmp_path / "s" / "subagents" / "agent-1.jsonl",
            _failure("2026-12-13T00:00:00Z", "u3", "Read", "x"),
        )
        assert transcripts.session_tokens(session) == 30
        assert transcripts.session_tokens(session, "2026-12-13") == 15
        assert transcripts.run_tokens(session) == 45
