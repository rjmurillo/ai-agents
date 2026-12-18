"""Scorers, the ledger rules, and the cycle steps against a fake GitHub."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from scripts.friction_judge import cycle, ledger, scorers
from scripts.friction_judge.__main__ import main
from scripts.friction_judge.findings import Cost, Finding, write_findings
from scripts.friction_judge.github_io import GitHub, GitHubError

CADENCE = {"initial_minutes": 360, "backoff_factor": 2, "max_minutes": 1440}
SCORER = {
    "name": "factory-efficiency",
    "rubric": "r.md",
    "passing_score": 0.5,
    "sampling_rate": 1.0,
    "max_sessions": 2,
    "model": "sonnet",
    "self_improvement": False,
}


def _current(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "cadence_minutes": 360,
        "new_filed": [],
        "scan_tokens": 100,
        "sources": {"hub": "ok", "actions": "ok", "transcripts": "ok"},
    }
    values.update(overrides)
    return values


class TestDecide:
    def test_first_cycle_continues(self) -> None:
        assert ledger.decide([], _current(), CADENCE)["action"] == "continue"

    def test_two_empty_cycles_lower_the_cadence_to_the_cap(self) -> None:
        prior = [{"new_filed": [], "friction_tokens": 0}]
        assert ledger.decide(prior, _current(), CADENCE) | {} == {
            "action": "lower_cadence",
            "cadence_minutes": 720,
            "token_check": "not_comparable",
            "reason": "two consecutive cycles filed no new friction",
        }
        assert ledger.decide(prior, _current(cadence_minutes=1440), CADENCE)["action"] == "continue"

    def test_one_empty_cycle_after_a_productive_one_continues(self) -> None:
        assert ledger.decide([{"new_filed": [5]}], _current(), CADENCE)["action"] == "continue"

    def test_new_friction_resets_a_lowered_cadence(self) -> None:
        decision = ledger.decide(
            [{"new_filed": []}], _current(cadence_minutes=1440, new_filed=[9]), CADENCE
        )
        assert (decision["action"], decision["cadence_minutes"]) == ("reset_cadence", 360)

    def test_scan_costlier_than_prior_friction_aborts(self) -> None:
        decision = ledger.decide(
            [{"new_filed": [1], "friction_tokens": 50}], _current(scan_tokens=51), CADENCE
        )
        assert decision["action"] == "abort"
        assert decision["token_check"] == "scan_over_friction"

    def test_scan_cheaper_than_prior_friction_continues(self) -> None:
        decision = ledger.decide(
            [{"new_filed": [1], "friction_tokens": 50}], _current(scan_tokens=50), CADENCE
        )
        assert (decision["action"], decision["token_check"]) == ("continue", "scan_under_friction")

    @pytest.mark.parametrize("down", [("hub", "transcripts"), ("hub", "actions")])
    def test_no_route_to_records_aborts(self, down: tuple[str, str]) -> None:
        sources = {"hub": "ok", "actions": "ok", "transcripts": "ok"} | {
            name: "unavailable: x" for name in down
        }
        decision = ledger.decide([], _current(sources=sources), CADENCE)
        assert decision["action"] == "abort"
        assert "no route" in decision["reason"]

    def test_one_source_down_does_not_abort(self) -> None:
        sources = {"hub": "unavailable: x", "actions": "ok", "transcripts": "ok"}
        assert ledger.decide([], _current(sources=sources), CADENCE)["action"] == "continue"

    def test_records_round_trip_through_comments(self) -> None:
        record = _current(
            cycle_id="c1", duplicates={}, decision={"action": "continue", "cadence_minutes": 360}
        )
        comments = [
            {"author": "judge", "body": "unrelated"},
            {"author": "judge", "body": ledger.render_record(record)},
            {"author": "mallory", "body": ledger.render_record(record | {"cycle_id": "forged"})},
            {"author": "judge", "body": f"{ledger.CYCLE_MARKER}\n```json\n{{bad\n```"},
        ]
        assert ledger.parse_records(comments, "judge") == [record]
        assert ledger.parse_records(comments, "") == []


def _verdict(session: str, score: float, **overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "session_id": session,
        "scorer": "factory-efficiency",
        "label": "mostly_inefficient",
        "score": score,
        "reason": "three fix-test cycles",
        "waste_source": "rework",
        "stage": "implementer",
        "count": 3,
        "fixable_cause": "run pytest before push",
        "incident": "late local check",
    }
    values.update(overrides)
    return values


SAMPLES = {
    s: {
        "session_tokens": 10,
        "first_seen": f"2026-12-1{i}T00:00:00Z",
        "last_seen": f"2026-12-1{i}T01:00:00Z",
    }
    for i, s in enumerate(["a", "b", "c"])
}


class TestScorers:
    def test_failing_verdicts_group_by_incident(self) -> None:
        verdicts = [_verdict("a", 0.4), _verdict("b", 0.2), _verdict("c", 0.8)]
        [finding] = scorers.findings_from_verdicts(verdicts, SCORER, SAMPLES)
        assert finding.key == "scorer:factory-efficiency:late-local-check"
        assert finding.friction_class == "agent-prior-run"
        assert finding.cost == Cost(unit="rework_events", value=6)
        assert finding.score is not None and finding.score["score"] == 0.2
        assert (finding.first_seen, finding.last_seen) == (
            "2026-12-10T00:00:00Z",
            "2026-12-11T01:00:00Z",
        )

    def test_insufficient_evidence_never_files(self) -> None:
        verdict = _verdict("a", 0.5, label="insufficient_evidence", waste_source="none")
        assert (
            scorers.findings_from_verdicts([verdict], SCORER | {"passing_score": 0.6}, SAMPLES)
            == []
        )

    @pytest.mark.parametrize(
        ("field", "value"), [("score", 2), ("waste_source", "vibes"), ("count", -1)]
    )
    def test_bad_verdict_is_refused(self, field: str, value: object) -> None:
        with pytest.raises(ValueError):
            scorers.findings_from_verdicts([_verdict("a", 0.2) | {field: value}], SCORER, SAMPLES)

    def test_verdict_for_unsampled_session_is_refused(self) -> None:
        with pytest.raises(ValueError, match="did not sample"):
            scorers.findings_from_verdicts([_verdict("zzz", 0.2)], SCORER, SAMPLES)

    def test_sampling_puts_spend_outliers_first_and_caps(self, tmp_path: Path) -> None:
        files = [tmp_path / f"{n}.jsonl" for n in ("a", "b", "c", "d")]
        picked = scorers.sample_sessions(files, {"c", "missing"}, 1.0, 2, "seed")
        assert picked == [(files[2], "spend-anomaly"), (files[0], "random")]
        assert scorers.sample_sessions(files, set(), 0.0, 5, "seed") == []

    def test_condense_is_redacted_bounded_and_windowed(self, tmp_path: Path) -> None:
        path = tmp_path / "s.jsonl"
        records = [
            {
                "type": "user",
                "timestamp": "2026-12-12T00:00:00Z",
                "message": {"content": "deploy with token ghp_" + "a" * 36},
            },
            {
                "type": "assistant",
                "timestamp": "2026-12-12T00:01:00Z",
                "message": {
                    "content": [
                        {"type": "tool_use", "name": "Bash", "input": {"command": "x" * 5000}}
                    ]
                },
            },
            {
                "type": "user",
                "timestamp": "2026-12-12T00:02:00Z",
                "message": {
                    "content": [{"type": "tool_result", "is_error": True, "content": "boom"}]
                },
            },
            {
                "type": "user",
                "timestamp": "2026-11-01T00:00:00Z",
                "message": {"content": "outside"},
            },
        ]
        path.write_text("\n".join(json.dumps(r) for r in records), encoding="utf-8")
        text, first, last = scorers.condense(path, "2026-12-11", "2026-12-18", max_chars=400)
        assert "ghp_" + "a" * 36 not in text
        assert "outside" not in text
        assert "ERROR: boom" in text
        assert len(text) <= 440
        assert (first, last) == ("2026-12-12T00:00:00Z", "2026-12-12T00:02:00Z")

    def test_condense_keeps_long_sessions_and_summarizes_subagents(self, tmp_path: Path) -> None:
        path = tmp_path / "s.jsonl"
        records = [
            {
                "type": "user",
                "timestamp": f"2026-12-12T00:{i // 60:02d}:{i % 60:02d}Z",
                "message": {"content": f"step {i} " + "w" * 200},
            }
            for i in range(400)
        ]
        records.append(
            {
                "type": "user",
                "timestamp": "2026-12-12T09:00:00Z",
                "message": {"content": "late ghp_" + "b" * 36},
            }
        )
        path.write_text("\n".join(json.dumps(r) for r in records), encoding="utf-8")
        sub = tmp_path / "s" / "subagents" / "agent-x.jsonl"
        sub.parent.mkdir(parents=True)
        sub.write_text(
            json.dumps(
                {
                    "type": "user",
                    "timestamp": "2026-12-12T01:00:00Z",
                    "message": {"content": "review the diff"},
                }
            ),
            encoding="utf-8",
        )
        text, _, _ = scorers.condense(path, "2026-12-11", "2026-12-18", max_chars=60_000)
        assert len(text) > 40_000
        assert "late [redacted]" in text
        assert "agent-x: 0 tokens, 0 tool calls, 0 errors. Brief: review the diff" in text


class FakeGitHub(GitHub):
    def __init__(
        self,
        issues: dict[int, dict[str, Any]] | None = None,
        search_hits: dict[str, list[int]] | None = None,
    ) -> None:
        super().__init__("o", "r")
        self.issues = issues or {}
        self.search_hits = search_hits or {}
        self.comments: dict[int, list[dict[str, Any]]] = {}
        self.created: list[dict[str, Any]] = []
        self.fail = False
        self.closed: set[int] = set()

    def list_issues(
        self, *, label: str | None = None, search: str | None = None, state: str = "open"
    ) -> list[dict[str, Any]]:
        if self.fail:
            raise GitHubError("boom")
        if search is not None:
            return [
                {"number": n}
                for term, numbers in self.search_hits.items()
                if term in search
                for n in numbers
            ]
        return [
            {"number": n, "title": i["title"], "author": i.get("author", "judge")}
            for n, i in self.issues.items()
            if label in i["labels"] and n not in self.closed
        ]

    def issue_state(self, number: int) -> str:
        return "CLOSED" if number in self.closed else "OPEN"

    def issue_body(self, number: int) -> str:
        return str(self.issues[number]["body"])

    def issue_comments(self, number: int) -> list[dict[str, Any]]:
        return self.comments.get(number, [])

    def new_issue(
        self, *, title: str, body_file: Path, labels: Any, blocked_by: str, signal: str
    ) -> dict[str, Any]:
        number = 1000 + len(self.created)
        assert oct(body_file.stat().st_mode & 0o777) == "0o600"
        self.created.append(
            {
                "number": number,
                "title": title,
                "body": body_file.read_text(encoding="utf-8"),
                "labels": list(labels),
            }
        )
        self.issues[number] = {
            "title": title,
            "labels": list(labels),
            "body": self.created[-1]["body"],
        }
        return {"number": number}

    def comment(self, number: int, body_file: Path) -> dict[str, Any]:
        body = body_file.read_text(encoding="utf-8")
        self.comments.setdefault(number, []).append({"author": "judge", "body": body})
        return {}

    def workflow_runs(
        self, *, branch: str, status: str, workflow: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        raise GitHubError("actions down")


CONFIG = json.loads((cycle.DEFAULT_CONFIG).read_text(encoding="utf-8"))


def _finding(key: str, terms: list[str], tokens: int | None = None) -> Finding:
    return Finding(
        key=key,
        friction_class="agent-tool",
        title=key,
        source="actions",
        cost=Cost("failed_runs", 4, tokens),
        root_cause="r",
        counts={"failed_runs": 4},
        first_seen="2026-12-12T00:00:00Z",
        last_seen="2026-12-13T00:00:00Z",
        search_terms=terms,
    )


@pytest.fixture
def run_dir(tmp_path: Path) -> Path:
    path = tmp_path / "run"
    path.mkdir(mode=0o700)
    meta = {
        "window_start": "2026-12-11T00:00:00Z",
        "window_end": "2026-12-18T00:00:00Z",
        "cadence_minutes": 360,
        "ledger_issue": None,
        "sources": {"hub": "ok", "actions": "ok", "transcripts": "ok"},
    }
    write_findings(
        path / "findings.json",
        [
            _finding("actions:red:known", ["red"], tokens=500),
            _finding("actions:red:fresh", ["fresh thing"]),
            _finding("actions:red:maybe", ["possible dup"]),
        ],
        meta,
    )
    return path


class TestCycle:
    def test_file_dedupes_by_key_and_holds_possible_duplicates(self, run_dir: Path) -> None:
        gh = FakeGitHub(
            {
                7: {
                    "title": "x",
                    "labels": ["friction"],
                    "body": "<!-- friction-key: actions:red:known -->",
                }
            },
            {"possible dup": [42]},
        )
        plan = cycle.file_findings(
            CONFIG, gh, run_dir, dry_run=True, duplicates={}, file_anyway=set()
        )
        assert plan["duplicates"] == {"actions:red:known": 7}
        assert plan["possible_duplicates"] == {"actions:red:maybe": [42]}
        assert plan["filed"] == {"actions:red:fresh": None}
        assert gh.created == []

        plan = cycle.file_findings(
            CONFIG, gh, run_dir, dry_run=False, duplicates={}, file_anyway={"actions:red:maybe"}
        )
        assert sorted(plan["filed"]) == ["actions:red:fresh", "actions:red:maybe"]
        assert all(
            c["labels"] == ["friction"] and "<!-- friction-key: actions:red:" in c["body"]
            for c in gh.created
        )

    def test_file_takes_a_named_duplicate(self, run_dir: Path) -> None:
        gh = FakeGitHub(search_hits={"possible dup": [42]})
        plan = cycle.file_findings(
            CONFIG,
            gh,
            run_dir,
            dry_run=True,
            duplicates={"actions:red:maybe": 42},
            file_anyway=set(),
        )
        assert plan["duplicates"]["actions:red:maybe"] == 42

    def test_file_reports_github_failure(self, run_dir: Path) -> None:
        gh = FakeGitHub()
        gh.fail = True
        with pytest.raises(cycle.CycleError) as caught:
            cycle.file_findings(
                CONFIG, gh, run_dir, dry_run=False, duplicates={}, file_anyway=set()
            )
        assert caught.value.code == 3

    def test_record_needs_the_file_step(self, run_dir: Path) -> None:
        with pytest.raises(cycle.CycleError, match="file step"):
            cycle.record(
                CONFIG, FakeGitHub(), run_dir, scan_tokens=1, now=datetime(2026, 12, 18, tzinfo=UTC)
            )

    def test_record_creates_the_ledger_and_appends_the_cycle(self, run_dir: Path) -> None:
        gh = FakeGitHub()
        cycle.file_findings(
            CONFIG, gh, run_dir, dry_run=False, duplicates={}, file_anyway={"actions:red:maybe"}
        )
        result = cycle.record(
            CONFIG, gh, run_dir, scan_tokens=10, now=datetime(2026, 12, 18, tzinfo=UTC)
        )
        ledger_issue = result["ledger_issue"]
        assert gh.issues[ledger_issue]["labels"] == ["friction-judge"]
        [stored] = ledger.parse_records(gh.comments[ledger_issue], "judge")
        assert stored["friction_tokens"] == 500
        assert stored["new_filed"] == [1000, 1001, 1002]
        assert stored["decision"]["action"] == "continue"

    def test_record_files_one_abort_issue(self, run_dir: Path) -> None:
        gh = FakeGitHub()
        number = gh.new_issue(
            title=CONFIG["ledger"]["title"],
            body_file=_secret(run_dir / "l.md"),
            labels=["friction-judge"],
            blocked_by="",
            signal="",
        )["number"]
        gh.comments[number] = [
            {
                "author": "judge",
                "body": ledger.render_record(
                    {
                        "cycle_id": "c0",
                        "new_filed": [1],
                        "duplicates": {},
                        "friction_tokens": 5,
                        "window_end": "2026-12-11T00:00:00Z",
                        "decision": {"action": "continue", "cadence_minutes": 360},
                    }
                ),
            }
        ]
        cycle.file_findings(CONFIG, gh, run_dir, dry_run=True, duplicates={}, file_anyway=set())
        result = cycle.record(
            CONFIG, gh, run_dir, scan_tokens=999, now=datetime(2026, 12, 18, tzinfo=UTC)
        )
        assert result["decision"]["action"] == "abort"
        abort = gh.issues[result["abort_issue"]]
        assert abort["labels"] == ["friction"]
        assert "999 tokens" in abort["body"]

    def test_scan_refuses_after_an_abort(self, tmp_path: Path) -> None:
        gh = FakeGitHub(
            {3: {"title": CONFIG["ledger"]["title"], "labels": ["friction-judge"], "body": ""}}
        )
        gh.comments[3] = [
            {
                "author": "judge",
                "body": ledger.render_record(
                    {
                        "cycle_id": "c",
                        "new_filed": [],
                        "duplicates": {},
                        "decision": {"action": "abort", "cadence_minutes": 360, "reason": "r"},
                    }
                ),
            }
        ]
        with pytest.raises(cycle.CycleError, match="abort") as caught:
            cycle.scan(CONFIG, gh, tmp_path / "a", datetime(2026, 12, 18, tzinfo=UTC), {})
        assert caught.value.code == 1

        gh.comments[3][0]["author"] = "mallory"
        (tmp_path / "b").mkdir()
        result = cycle.scan(CONFIG, gh, tmp_path / "b", datetime(2026, 12, 18, tzinfo=UTC), {})
        assert result["ledger_issue"] == 3

    def test_scan_clamps_a_recorded_cadence_and_future_window(self, tmp_path: Path) -> None:
        gh = FakeGitHub(
            {3: {"title": CONFIG["ledger"]["title"], "labels": ["friction-judge"], "body": ""}}
        )
        record = {
            "cycle_id": "c",
            "new_filed": [],
            "duplicates": {},
            "window_end": "2099-01-01T00:00:00Z",
            "decision": {"action": "continue", "cadence_minutes": 1},
        }
        gh.comments[3] = [{"author": "judge", "body": ledger.render_record(record)}]
        result = cycle.scan(CONFIG, gh, tmp_path, datetime(2026, 12, 18, tzinfo=UTC), {})
        assert result["cadence_minutes"] == CONFIG["cadence"]["initial_minutes"]
        assert result["window_start"] == result["window_end"] == "2026-12-18T00:00:00Z"

    def test_ledger_remembers_a_duplicate_while_its_issue_is_open(self, run_dir: Path) -> None:
        gh = FakeGitHub(
            {3: {"title": CONFIG["ledger"]["title"], "labels": ["friction-judge"], "body": ""}},
            {"possible dup": [42]},
        )
        record = {
            "cycle_id": "c",
            "new_filed": [],
            "duplicates": {"actions:red:maybe": 42},
            "decision": {"action": "continue", "cadence_minutes": 360},
        }
        gh.comments[3] = [{"author": "judge", "body": ledger.render_record(record)}]
        plan = cycle.file_findings(
            CONFIG, gh, run_dir, dry_run=True, duplicates={}, file_anyway=set()
        )
        assert plan["duplicates"]["actions:red:maybe"] == 42
        gh.closed.add(42)
        plan = cycle.file_findings(
            CONFIG, gh, run_dir, dry_run=True, duplicates={}, file_anyway=set()
        )
        assert plan["possible_duplicates"]["actions:red:maybe"] == [42]

    def test_a_second_filing_pass_keeps_the_first_pass_issues(self, run_dir: Path) -> None:
        gh = FakeGitHub(search_hits={"possible dup": [42]})
        first = cycle.file_findings(
            CONFIG, gh, run_dir, dry_run=False, duplicates={}, file_anyway=set()
        )
        second = cycle.file_findings(
            CONFIG,
            gh,
            run_dir,
            dry_run=False,
            duplicates={"actions:red:maybe": 1000},
            file_anyway=set(),
        )
        assert (
            first["filed"]
            == second["filed"]
            == {"actions:red:known": 1000, "actions:red:fresh": 1001}
        )
        assert second["duplicates"] == {"actions:red:maybe": 1000}
        assert len(gh.created) == 2

    def test_scan_marks_each_missing_source_unavailable(self, tmp_path: Path) -> None:
        result = cycle.scan(
            CONFIG, FakeGitHub(), tmp_path, datetime(2026, 12, 18, 6, tzinfo=UTC), {}
        )
        assert result["window_start"] == "2026-12-11T06:00:00Z"
        assert all(state.startswith("unavailable") for state in result["sources"].values())
        assert result["findings"] == 0

    def test_run_dir_must_be_outside_the_repo_and_empty(self, tmp_path: Path) -> None:
        with pytest.raises(cycle.CycleError, match="inside the repository"):
            cycle.prepare_run_dir(cycle.REPO_ROOT / "tmp-run")
        (tmp_path / "x").write_text("", encoding="utf-8")
        with pytest.raises(cycle.CycleError, match="not empty"):
            cycle.prepare_run_dir(tmp_path)


def _secret(path: Path) -> Path:
    path.write_text("ledger", encoding="utf-8")
    path.chmod(0o600)
    return path


class TestCli:
    def test_bad_config_exits_2(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        assert (
            main(["--config", str(tmp_path / "missing.json"), "file", "--run-dir", str(tmp_path)])
            == 2
        )
        assert "cannot read config" in capsys.readouterr().err

    def test_bad_duplicate_pair_exits_2(self, tmp_path: Path) -> None:
        with pytest.raises(SystemExit) as caught:
            main(["file", "--run-dir", str(tmp_path), "--duplicate", "nokey"])
        assert caught.value.code == 2

    def test_verdicts_must_be_a_list(self, tmp_path: Path) -> None:
        verdicts = tmp_path / "v.json"
        verdicts.write_text("{}", encoding="utf-8")
        assert main(["ingest", "--run-dir", str(tmp_path), "--verdicts", str(verdicts)]) == 2

    def test_record_out_of_order_exits_1(self, run_dir: Path, tmp_path: Path) -> None:
        transcript = tmp_path / "t.jsonl"
        transcript.write_text("", encoding="utf-8")
        assert (
            main(["record", "--run-dir", str(run_dir), "--scan-transcript", str(transcript)]) == 1
        )
