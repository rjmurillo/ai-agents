"""Tests for scripts/factory/improvement_loop.py. No network: GitHub helpers are patched."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml

from scripts.factory import improvement_loop as il

BLUEPRINT_PATH = il.DEFAULT_BLUEPRINT

CONFIG: dict[str, Any] = {
    "issue_label": "friction",
    "ledger_issue_title": "Ledger",
    "ledger_label": "factory-loop",
    "cycle_marker": "<!-- cycle -->",
    "attempt_marker": "<!-- attempt -->",
    "min_failed_runs": 10,
    "abort_after_cycles_without_pr": 2,
    "cost_ranking": {
        "tokens_per_agent_minute": 50000,
        "minutes_per_retry": 2,
        "minutes_per_blocked_hour": 60,
    },
    "protected_paths": [
        "evals/**",
        ".claude/settings.json",
        ".project-toolkit/factory/**",
        "**/secret.txt",
    ],
    "scoreboard_window_days": 7,
    "scoreboard_metrics": [
        "cost_per_merged_pr_usd",
        "prs_per_1k_usd",
        "agent_hours_per_pr",
        "human_touchpoints_per_merged_pr",
        "revert_rate",
        "scorer_weighted_pass_rate",
        "factory_share_of_merged_prs",
    ],
}


# ---------------------------------------------------------------------------
# validate
# ---------------------------------------------------------------------------


@pytest.fixture
def blueprint_dir(tmp_path: Path) -> Path:
    """A copy of the real blueprint and prompts that a test can break."""
    source = BLUEPRINT_PATH.parent
    target = tmp_path / "loop"
    (target / "prompts").mkdir(parents=True)
    (target / "blueprint.yaml").write_text(
        (source / "blueprint.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    for prompt in (source / "prompts").glob("*.md"):
        (target / "prompts" / prompt.name).write_text("prompt\n", encoding="utf-8")
    return target


def _load(directory: Path) -> dict[str, Any]:
    return yaml.safe_load((directory / "blueprint.yaml").read_text(encoding="utf-8"))


def _save(directory: Path, data: dict[str, Any]) -> None:
    (directory / "blueprint.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")


class TestValidate:
    def test_real_blueprint_is_valid(self) -> None:
        data, yaml_error = il._read_yaml(BLUEPRINT_PATH)
        assert yaml_error is None
        assert il.validate_blueprint(data, BLUEPRINT_PATH.parent) == []

    def test_copy_passes(self, blueprint_dir: Path) -> None:
        assert il.validate_blueprint(_load(blueprint_dir), blueprint_dir) == []

    def test_missing_top_level_key(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        del data["types"]
        errors = il.validate_blueprint(data, blueprint_dir)
        assert "types is missing" in errors

    def test_duplicate_stage_id(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        data["stages"][1]["id"] = data["stages"][0]["id"]
        errors = il.validate_blueprint(data, blueprint_dir)
        assert any("duplicated" in e for e in errors)

    def test_missing_prompt_file(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        data["stages"][0]["prompt"] = "prompts/nope.md"
        errors = il.validate_blueprint(data, blueprint_dir)
        assert any("nope.md does not exist" in e for e in errors)

    def test_unknown_stage_type(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        data["stages"][1]["inputs"]["finding"] = "Nonsense"
        errors = il.validate_blueprint(data, blueprint_dir)
        assert any("unknown type 'Nonsense'" in e for e in errors)

    def test_unknown_type_inside_list(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        data["stages"][0]["outputs"]["queue"] = "list[Nonsense]"
        assert il.validate_blueprint(data, blueprint_dir)

    def test_next_must_be_string(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        data["stages"][0]["next"] = ["ledger"]
        errors = il.validate_blueprint(data, blueprint_dir)
        assert any("next must be a string" in e for e in errors)

    def test_config_wrong_primitive_type(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        data["config"]["min_failed_runs"] = "ten"
        errors = il.validate_blueprint(data, blueprint_dir)
        assert "config.min_failed_runs must be int" in errors

    def test_config_bool_is_not_int(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        data["config"]["min_failed_runs"] = True
        assert il.validate_blueprint(data, blueprint_dir)

    def test_config_missing_key(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        del data["config"]["cycle_marker"]
        assert "config.cycle_marker is missing" in il.validate_blueprint(data, blueprint_dir)

    def test_cost_ranking_must_be_positive(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        data["config"]["cost_ranking"]["tokens_per_agent_minute"] = 0
        errors = il.validate_blueprint(data, blueprint_dir)
        assert any("tokens_per_agent_minute" in e for e in errors)

    def test_non_mapping_blueprint(self, tmp_path: Path) -> None:
        assert il.validate_blueprint(["x"], tmp_path) == ["blueprint must be a mapping"]

    def test_cli_valid(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert il.main(["validate"]) == il.EXIT_OK
        assert json.loads(capsys.readouterr().out) == {"valid": True}

    def test_cli_invalid_exits_one(
        self, blueprint_dir: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        data = _load(blueprint_dir)
        del data["stages"]
        _save(blueprint_dir, data)
        code = il.main(["validate", "--blueprint", str(blueprint_dir / "blueprint.yaml")])
        out = json.loads(capsys.readouterr().out)
        assert code == il.EXIT_LOGIC
        assert out["valid"] is False
        assert "stages is missing" in out["errors"]

    def test_cli_invalid_yaml_exits_one(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        bad = tmp_path / "bad.yaml"
        bad.write_text("a: [unclosed\n", encoding="utf-8")
        assert il.main(["validate", "--blueprint", str(bad)]) == il.EXIT_LOGIC
        assert json.loads(capsys.readouterr().out)["valid"] is False

    def test_cli_missing_file_exits_two(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        code = il.main(["validate", "--blueprint", str(tmp_path / "none.yaml")])
        assert code == il.EXIT_CONFIG
        assert "error" in json.loads(capsys.readouterr().out)


class TestValueMatching:
    @pytest.mark.parametrize(
        ("value", "expr", "expected"),
        [
            (1, "int", True),
            (True, "int", False),
            (1, "float", True),
            ("a", "float", False),
            (["a"], "list[str]", True),
            (["a", 1], "list[str]", False),
            ({"a": 1}, "dict", True),
            ({"a": 1}, "dict[str, int]", True),
            ({"a": "x"}, "dict[str, int]", False),
        ],
    )
    def test_primitives_and_generics(self, value: Any, expr: str, expected: bool) -> None:
        assert il.value_matches(value, expr, {}) is expected

    def test_named_type_requires_exact_fields(self) -> None:
        types = {"M": {"a": "int"}}
        assert il.value_matches({"a": 1}, "M", types)
        assert not il.value_matches({"a": 1, "b": 2}, "M", types)
        assert not il.value_matches({}, "M", types)
        assert not il.value_matches({"a": 1}, "Unknown", types)


# ---------------------------------------------------------------------------
# queue: parse, classify, rank
# ---------------------------------------------------------------------------


def _fenced(**overrides: Any) -> str:
    payload = {
        "friction_class": "flaky-ci",
        "metric": "retries per run",
        "failed_runs": 12,
        "cost": {"tokens": 100000, "wall_minutes": 5, "retries": 3, "blocked_hours": 0.5},
        "evidence": ["run 1", "run 2"],
        "suspected_root_cause": "cache miss",
    }
    payload.update(overrides)
    return "Summary\n\n```friction-finding\n" + json.dumps(payload) + "\n```\n"


def _issue(number: int, body: str, created: str = "2026-01-01T00:00:00Z", **extra: Any) -> dict:
    return {
        "number": number,
        "title": f"issue {number}",
        "html_url": f"https://example.test/{number}",
        "created_at": created,
        "body": body,
        **extra,
    }


class TestParse:
    def test_fenced_block(self) -> None:
        finding = il.parse_finding(_fenced())
        assert finding.source == "fenced"
        assert finding.friction_class == "flaky-ci"
        assert finding.failed_runs == 12
        assert finding.cost == {
            "tokens": 100000.0,
            "wall_minutes": 5.0,
            "retries": 3.0,
            "blocked_hours": 0.5,
        }
        assert finding.evidence == ["run 1", "run 2"]
        assert finding.suspected_root_cause == "cache miss"

    def test_fenced_wins_over_prose(self) -> None:
        body = _fenced(failed_runs=11) + "\nFailed runs: 99\n"
        assert il.parse_finding(body).failed_runs == 11

    def test_broken_fenced_json_falls_back_to_prose(self) -> None:
        body = "```friction-finding\n{not json\n```\nFailed runs: 14\nRetries: 2"
        finding = il.parse_finding(body)
        assert finding.source == "prose"
        assert finding.failed_runs == 14

    def test_fenced_ignores_non_numeric_cost_and_bool_runs(self) -> None:
        finding = il.parse_finding(_fenced(failed_runs=True, cost={"tokens": "lots"}))
        assert finding.failed_runs is None
        assert finding.cost == {}

    def test_prose_fallback(self) -> None:
        body = (
            "Friction class: slow-tests\n"
            "Failed runs: 1,250\n"
            "Tokens: 2,500,000\n"
            "Retries: 4\n"
            "Wall time minutes: 12.5\n"
            "Blocked hours: 1.5\n"
        )
        finding = il.parse_finding(body)
        assert finding.source == "prose"
        assert finding.friction_class == "slow-tests"
        assert finding.failed_runs == 1250
        assert finding.cost == {
            "tokens": 2500000.0,
            "retries": 4.0,
            "wall_minutes": 12.5,
            "blocked_hours": 1.5,
        }

    def test_prose_is_case_insensitive_and_tolerates_bold(self) -> None:
        finding = il.parse_finding("**FAILED RUNS**: 10\n**wall:** 3")
        assert finding.failed_runs == 10
        assert finding.cost == {"wall_minutes": 3.0}

    def test_empty_and_none_body(self) -> None:
        for body in (None, ""):
            finding = il.parse_finding(body)
            assert finding.failed_runs is None
            assert finding.cost == {}
            assert finding.source == "none"

    def test_comma_only_number_is_ignored(self) -> None:
        assert il.parse_finding("Failed runs: ,").failed_runs is None


class TestCost:
    def test_formula(self) -> None:
        cost = {"tokens": 100000.0, "wall_minutes": 5.0, "retries": 3.0, "blocked_hours": 0.5}
        # 100000 / 50000 + 5 + 3 * 2 + 0.5 * 60 = 2 + 5 + 6 + 30
        assert il.compute_cost_agent_minutes(cost, CONFIG["cost_ranking"]) == 43.0

    def test_missing_parts_are_zero(self) -> None:
        assert il.compute_cost_agent_minutes({"retries": 2.0}, CONFIG["cost_ranking"]) == 4.0
        assert il.compute_cost_agent_minutes({}, CONFIG["cost_ranking"]) == 0.0


class TestClassify:
    def test_unparsed_without_failed_runs(self) -> None:
        finding = il.parse_finding("Tokens: 500000")
        assert il.classify_finding(finding, [], CONFIG) == "unparsed"

    def test_unparsed_without_cost_part(self) -> None:
        finding = il.parse_finding("Failed runs: 50")
        assert il.classify_finding(finding, [], CONFIG) == "unparsed"

    def test_below_threshold_at_nine_ready_at_ten(self) -> None:
        nine = il.parse_finding("Failed runs: 9\nRetries: 1")
        ten = il.parse_finding("Failed runs: 10\nRetries: 1")
        assert il.classify_finding(nine, [], CONFIG) == "below_threshold"
        assert il.classify_finding(ten, [], CONFIG) == "ready"

    def test_attempt_marker_wins_over_ready_and_unparsed(self) -> None:
        marked = ["thanks", "x <!-- attempt --> y"]
        ready = il.parse_finding("Failed runs: 50\nRetries: 1")
        garbage = il.parse_finding("nothing useful")
        assert il.classify_finding(ready, marked, CONFIG) == "attempted"
        assert il.classify_finding(garbage, marked, CONFIG) == "attempted"

    def test_other_comments_do_not_mark_attempted(self) -> None:
        finding = il.parse_finding("Failed runs: 50\nRetries: 1")
        assert il.classify_finding(finding, ["plain", ""], CONFIG) == "ready"


class TestBuildQueue:
    def test_ranking_cost_then_runs_then_age(self) -> None:
        issues = [
            _issue(1, "Failed runs: 10\nRetries: 5", "2026-03-01T00:00:00Z"),  # cost 10
            _issue(2, "Failed runs: 30\nRetries: 5", "2026-03-02T00:00:00Z"),  # cost 10, more runs
            _issue(3, "Failed runs: 10\nRetries: 5", "2026-02-01T00:00:00Z"),  # cost 10, older
            _issue(4, "Failed runs: 10\nRetries: 50", "2026-04-01T00:00:00Z"),  # cost 100
        ]
        queue = il.build_queue(issues, {}, CONFIG)
        assert [item["issue"] for item in queue["ready"]] == [4, 2, 3, 1]
        assert queue["ready"][0]["cost_agent_minutes"] == 100.0

    def test_groups_counts_and_pr_skip(self) -> None:
        issues = [
            _issue(1, "Failed runs: 20\nRetries: 1"),
            _issue(2, "Failed runs: 3\nRetries: 1"),
            _issue(3, "free text only"),
            _issue(4, "Failed runs: 20\nRetries: 1"),
            _issue(5, "Failed runs: 20\nRetries: 1", pull_request={"url": "x"}),
        ]
        queue = il.build_queue(issues, {4: ["<!-- attempt -->"]}, CONFIG)
        assert queue["label"] == "friction"
        assert queue["counts"] == {
            "ready": 1,
            "below_threshold": 1,
            "unparsed": 1,
            "attempted": 1,
            "total": 4,
        }
        assert [i["issue"] for i in queue["attempted"]] == [4]
        item = queue["ready"][0]
        assert {"issue", "title", "url", "created_at", "failed_runs", "cost"} <= set(item)

    def test_cmd_queue_uses_comments_only_when_present(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        fetched: list[int] = []
        issues = [
            _issue(1, "Failed runs: 20\nRetries: 1", comments=1),
            _issue(2, "Failed runs: 20\nRetries: 1", comments=0),
        ]
        monkeypatch.setattr(il, "resolve_repo_params", lambda: SimpleNamespace(owner="o", repo="r"))
        monkeypatch.setattr(il, "fetch_open_issues", lambda o, r, label: issues)

        def comments(owner: str, repo: str, number: int) -> list[dict]:
            fetched.append(number)
            return [{"body": "<!-- factory-loop:attempt -->"}]

        monkeypatch.setattr(il, "fetch_comments", comments)
        assert il.main(["queue"]) == il.EXIT_OK
        out = json.loads(capsys.readouterr().out)
        assert fetched == [1]
        assert [i["issue"] for i in out["attempted"]] == [1]
        assert [i["issue"] for i in out["ready"]] == [2]


# ---------------------------------------------------------------------------
# ledger
# ---------------------------------------------------------------------------

MARKER = CONFIG["cycle_marker"]


def _record(cycle: int, outcome: str) -> dict[str, Any]:
    return {
        "cycle": cycle,
        "started_at": "2026-01-01T00:00:00Z",
        "worked": [1],
        "prs": [],
        "outcome": outcome,
        "scoreboard": {},
    }


def _comment(record: dict[str, Any], comment_id: int = 1) -> dict[str, Any]:
    return {"id": comment_id, "body": il.render_cycle_comment(record, MARKER)}


def _records(*outcomes: str) -> list[dict[str, Any]]:
    return [_record(i + 1, outcome) for i, outcome in enumerate(outcomes)]


class TestLedgerSummary:
    def test_noop_skipped_streak_two_aborts(self) -> None:
        summary = il.summarize_ledger(_records("pr", "no-pr", "no-op", "no-pr"), 2)
        assert summary == {"last_cycle": 4, "streak_without_pr": 2, "abort": True}

    def test_pr_resets_streak(self) -> None:
        summary = il.summarize_ledger(_records("no-pr", "no-pr", "pr", "no-pr"), 2)
        assert summary == {"last_cycle": 4, "streak_without_pr": 1, "abort": False}

    def test_empty_ledger(self) -> None:
        summary = il.summarize_ledger([], 2)
        assert summary == {"last_cycle": 0, "streak_without_pr": 0, "abort": False}

    def test_only_noops(self) -> None:
        summary = il.summarize_ledger(_records("no-op", "no-op"), 2)
        assert summary == {"last_cycle": 2, "streak_without_pr": 0, "abort": False}

    def test_newest_aborted_sets_abort(self) -> None:
        summary = il.summarize_ledger(_records("pr", "aborted", "no-op"), 2)
        assert summary["abort"] is True
        assert summary["streak_without_pr"] == 0

    def test_old_aborted_does_not_abort_after_pr(self) -> None:
        assert il.summarize_ledger(_records("aborted", "pr"), 2)["abort"] is False

    def test_order_is_by_cycle_not_position(self) -> None:
        shuffled = [_record(3, "pr"), _record(1, "no-pr"), _record(2, "no-pr")]
        summary = il.summarize_ledger(shuffled, 2)
        assert summary == {"last_cycle": 3, "streak_without_pr": 0, "abort": False}


class TestParseCycleRecords:
    def test_reads_marker_comments_and_flags_bad_ones(self) -> None:
        comments = [
            _comment(_record(1, "pr"), 10),
            {"id": 11, "body": "no marker here"},
            {"id": 12, "body": f"{MARKER}\n```json\n{{broken\n```"},
            {"id": 13, "body": f"{MARKER}\nno block"},
            {"id": 14, "body": f"{MARKER}\n```json\n{json.dumps(_record(2, 'bogus'))}\n```"},
            {"id": 15, "body": None},
        ]
        records, unreadable = il.parse_cycle_records(comments, MARKER)
        assert [r["cycle"] for r in records] == [1]
        assert unreadable == [12, 13, 14]


class TestValidateCycleRecord:
    types = yaml.safe_load(BLUEPRINT_PATH.read_text(encoding="utf-8"))["types"]

    def test_valid(self) -> None:
        assert il.validate_cycle_record(_record(1, "pr"), self.types) == []

    def test_missing_unknown_and_bad_outcome(self) -> None:
        record = _record(1, "later")
        del record["prs"]
        record["extra"] = 1
        errors = il.validate_cycle_record(record, self.types)
        assert "field 'prs' is missing" in errors
        assert "field 'extra' is not in types.CycleRecord" in errors
        assert any("outcome" in e for e in errors)

    def test_wrong_types_and_zero_cycle(self) -> None:
        record = _record(0, "pr")
        record["worked"] = ["one"]
        errors = il.validate_cycle_record(record, self.types)
        assert any("'worked'" in e for e in errors)
        assert "field 'cycle' must be at least 1" in errors

    def test_not_an_object_and_missing_type(self) -> None:
        assert il.validate_cycle_record([], self.types) == ["record must be a JSON object"]
        assert il.validate_cycle_record({}, {}) == ["blueprint types.CycleRecord is missing"]


class FakeGitHub:
    """Patches the GitHub helpers used by the ledger subcommand."""

    def __init__(
        self, monkeypatch: pytest.MonkeyPatch, comments: list[dict], exists: bool = True
    ) -> None:
        self.comments = comments
        self.posted: list[tuple[int, str]] = []
        self.gh_calls: list[list[str]] = []
        issue = {"number": 7, "title": "Factory improvement loop: cycle ledger", "html_url": "u"}
        self.issues = [issue] if exists else []
        monkeypatch.setattr(il, "resolve_repo_params", lambda: SimpleNamespace(owner="o", repo="r"))
        monkeypatch.setattr(il, "gh_api_paginated", lambda endpoint: self.issues)
        monkeypatch.setattr(il, "get_issue_comments", lambda o, r, n: self.comments)
        monkeypatch.setattr(il, "create_issue_comment", self._post)
        monkeypatch.setattr(il, "_run_gh", self._gh)

    def _post(self, owner: str, repo: str, number: int, body: str) -> dict:
        self.posted.append((number, body))
        return {"html_url": "https://example.test/c/1"}

    def _gh(self, args: list[str], timeout: int = 10) -> subprocess.CompletedProcess[str]:
        self.gh_calls.append(args)
        if "labels/" in args[1]:
            return subprocess.CompletedProcess(args, 1, "", "gh: Not Found (HTTP 404)")
        return subprocess.CompletedProcess(args, 0, json.dumps({"number": 7}), "")


def _write_record(tmp_path: Path, record: dict[str, Any]) -> Path:
    path = tmp_path / "record.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


class TestLedgerCommand:
    def test_absent_ledger_reports_empty_state(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        FakeGitHub(monkeypatch, [], exists=False)
        assert il.main(["ledger"]) == il.EXIT_OK
        assert json.loads(capsys.readouterr().out) == {
            "exists": False,
            "last_cycle": 0,
            "streak_without_pr": 0,
            "abort": False,
        }

    def test_reads_existing_ledger(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        marker = il.load_blueprint(BLUEPRINT_PATH)["config"]["cycle_marker"]
        comments = [
            {"id": i, "body": il.render_cycle_comment(r, marker)}
            for i, r in enumerate(_records("pr", "no-pr", "no-op", "no-pr"), start=1)
        ]
        FakeGitHub(monkeypatch, comments)
        assert il.main(["ledger"]) == il.EXIT_OK
        out = json.loads(capsys.readouterr().out)
        assert out["exists"] is True
        assert (out["last_cycle"], out["streak_without_pr"], out["abort"]) == (4, 2, True)

    def test_append_refuses_wrong_cycle_number(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        marker = il.load_blueprint(BLUEPRINT_PATH)["config"]["cycle_marker"]
        fake = FakeGitHub(
            monkeypatch, [{"id": 1, "body": il.render_cycle_comment(_record(1, "pr"), marker)}]
        )
        path = _write_record(tmp_path, _record(3, "pr"))
        assert il.main(["ledger", "--append", str(path)]) == il.EXIT_LOGIC
        assert "last_cycle + 1" in json.loads(capsys.readouterr().out)["error"]
        assert fake.posted == []

    def test_append_refuses_same_cycle_again(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        marker = il.load_blueprint(BLUEPRINT_PATH)["config"]["cycle_marker"]
        fake = FakeGitHub(
            monkeypatch, [{"id": 1, "body": il.render_cycle_comment(_record(1, "pr"), marker)}]
        )
        path = _write_record(tmp_path, _record(1, "pr"))
        assert il.main(["ledger", "--append", str(path)]) == il.EXIT_LOGIC
        assert fake.posted == []

    def test_append_rejects_invalid_record_before_any_network(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        def boom() -> None:
            raise AssertionError("network touched")

        monkeypatch.setattr(il, "resolve_repo_params", boom)
        path = _write_record(tmp_path, _record(1, "mystery"))
        assert il.main(["ledger", "--append", str(path)]) == il.EXIT_LOGIC

    def test_append_missing_file_is_config_error(self, tmp_path: Path) -> None:
        assert il.main(["ledger", "--append", str(tmp_path / "none.json")]) == il.EXIT_CONFIG

    def test_append_bad_json_is_logic_error(self, tmp_path: Path) -> None:
        path = tmp_path / "r.json"
        path.write_text("{oops", encoding="utf-8")
        assert il.main(["ledger", "--append", str(path)]) == il.EXIT_LOGIC

    def test_dry_run_posts_and_creates_nothing(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        fake = FakeGitHub(monkeypatch, [], exists=False)
        path = _write_record(tmp_path, _record(1, "no-op"))
        assert il.main(["ledger", "--append", str(path), "--dry-run"]) == il.EXIT_OK
        out = json.loads(capsys.readouterr().out)
        assert out["dry_run"] is True
        assert out["would_create_issue"] is True
        assert out["comment"].startswith("<!-- factory-loop:cycle -->\n```json\n")
        assert fake.posted == []
        assert fake.gh_calls == []

    def test_append_creates_label_issue_and_posts(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        fake = FakeGitHub(monkeypatch, [], exists=False)
        path = _write_record(tmp_path, _record(1, "pr"))
        assert il.main(["ledger", "--append", str(path)]) == il.EXIT_OK
        out = json.loads(capsys.readouterr().out)
        assert out["posted"] is True
        assert out["created_issue"] is True
        assert len(fake.posted) == 1
        number, body = fake.posted[0]
        assert number == 7
        assert body.startswith("<!-- factory-loop:cycle -->\n```json\n")
        assert json.loads(body.split("```json\n")[1].rsplit("\n```", 1)[0])["cycle"] == 1
        joined = [" ".join(call) for call in fake.gh_calls]
        assert any("labels" in c and "-X POST" in c for c in joined)
        assert any("issues" in c and "labels[]=factory-loop" in c for c in joined)

    def test_dry_run_without_append_is_rejected(self) -> None:
        assert il.main(["ledger", "--dry-run"]) == il.EXIT_LOGIC


# ---------------------------------------------------------------------------
# check-paths
# ---------------------------------------------------------------------------


class TestProtectedPaths:
    @pytest.mark.parametrize(
        ("path", "expected"),
        [
            ("evals/cases/a.yaml", "evals/**"),
            ("evals/a.yaml", "evals/**"),
            ("./evals/a.yaml", "evals/**"),
            (".claude/settings.json", ".claude/settings.json"),
            (
                ".project-toolkit/factory/improvement-loop/blueprint.yaml",
                ".project-toolkit/factory/**",
            ),
            ("secret.txt", "**/secret.txt"),
            ("a/b/secret.txt", "**/secret.txt"),
            ("scripts/factory/improvement_loop.py", None),
            ("evalsx/a.yaml", None),
            ("docs/evals/a.yaml", None),
            (".claude/settings.json.bak", None),
            (".claude/settings.local.json", None),
            ("mysecret.txt", None),
        ],
    )
    def test_matching(self, path: str, expected: str | None) -> None:
        assert il.match_protected(path, CONFIG["protected_paths"]) == expected

    def test_single_star_does_not_cross_directories(self) -> None:
        assert il.match_protected("a/b.txt", ["a/*.txt"]) == "a/*.txt"
        assert il.match_protected("a/c/b.txt", ["a/*.txt"]) is None

    def test_question_mark_and_special_characters(self) -> None:
        assert il.match_protected("a1.py", ["a?.py"]) == "a?.py"
        assert il.match_protected("a/b.py", ["a?.py"]) is None
        assert il.match_protected("x+y.py", ["x+y.py"]) == "x+y.py"


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.test",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        cwd=cwd,
        check=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )


class TestChangedPaths:
    def test_collects_committed_uncommitted_and_untracked(self, tmp_path: Path) -> None:
        _git(tmp_path, "init", "-q", "-b", "main")
        (tmp_path / "keep.txt").write_text("a", encoding="utf-8")
        (tmp_path / "evals").mkdir()
        (tmp_path / "evals" / "old.yaml").write_text("a", encoding="utf-8")
        _git(tmp_path, "add", ".")
        _git(tmp_path, "commit", "-q", "-m", "base")
        _git(tmp_path, "checkout", "-q", "-b", "feature")
        (tmp_path / "committed.txt").write_text("b", encoding="utf-8")
        _git(tmp_path, "add", ".")
        _git(tmp_path, "commit", "-q", "-m", "work")
        (tmp_path / "keep.txt").write_text("changed", encoding="utf-8")
        (tmp_path / "untracked file.txt").write_text("c", encoding="utf-8")
        (tmp_path / "evals" / "old.yaml").rename(tmp_path / "moved.yaml")

        paths = il.changed_paths("main", tmp_path)
        assert paths == [
            "committed.txt",
            "evals/old.yaml",
            "keep.txt",
            "moved.yaml",
            "untracked file.txt",
        ]
        patterns = CONFIG["protected_paths"]
        assert il.match_protected("evals/old.yaml", patterns) == "evals/**"

    def test_option_like_base_is_rejected(self, tmp_path: Path) -> None:
        with pytest.raises(il.LoopError) as excinfo:
            il.changed_paths("--output=x", tmp_path)
        assert excinfo.value.code == il.EXIT_LOGIC

    def test_unknown_ref_is_external_error(self, tmp_path: Path) -> None:
        _git(tmp_path, "init", "-q", "-b", "main")
        with pytest.raises(il.LoopError) as excinfo:
            il.changed_paths("nope", tmp_path)
        assert excinfo.value.code == il.EXIT_EXTERNAL


class TestCheckPathsCommand:
    def test_offending_exits_one(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setattr(il, "changed_paths", lambda base, cwd: ["evals/x.yaml", "src/ok.py"])
        assert il.main(["check-paths", "--base", "main"]) == il.EXIT_LOGIC
        out = json.loads(capsys.readouterr().out)
        assert out["offending"] == [{"path": "evals/x.yaml", "pattern": "evals/**"}]
        assert out["checked"] == 2

    def test_clean_exits_zero(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setattr(il, "changed_paths", lambda base, cwd: ["src/ok.py"])
        assert il.main(["check-paths", "--base", "main"]) == il.EXIT_OK
        assert json.loads(capsys.readouterr().out)["offending"] == []


# ---------------------------------------------------------------------------
# scoreboard
# ---------------------------------------------------------------------------

METRICS = CONFIG["scoreboard_metrics"]


def _pr(title: str, body: str | None) -> dict[str, Any]:
    return {"title": title, "body": body}


PRS = [
    _pr(
        "feat: a", "text\n\n\U0001f916 Generated with [Claude Code](https://claude.com/claude-code)"
    ),
    _pr("fix: b", "Co-authored-by: Claude <noreply@anthropic.com>"),
    _pr('Revert "feat: a"', "plain"),
    _pr("revert: c", None),
    _pr("docs: d", "human written"),
]


class TestScoreboard:
    def test_factory_share_and_revert_rate(self) -> None:
        board = il.compute_scoreboard(PRS, METRICS)
        share = board["factory_share_of_merged_prs"]
        assert (share["numerator"], share["denominator"], share["value"]) == (2, 5, 0.4)
        assert share["status"] == "MEASURED"
        revert = board["revert_rate"]
        assert (revert["numerator"], revert["denominator"], revert["value"]) == (2, 5, 0.4)

    def test_other_metrics_not_measured_with_reasons(self) -> None:
        board = il.compute_scoreboard(PRS, METRICS)
        for name in (
            "cost_per_merged_pr_usd",
            "prs_per_1k_usd",
            "agent_hours_per_pr",
            "human_touchpoints_per_merged_pr",
            "scorer_weighted_pass_rate",
        ):
            assert board[name]["value"] is None
            assert board[name]["status"] == "NOT MEASURED"
            assert board[name]["reason"]
        assert "owner account" in board["human_touchpoints_per_merged_pr"]["reason"]
        assert "hub logs" in board["cost_per_merged_pr_usd"]["reason"]

    def test_unknown_metric_is_not_measured(self) -> None:
        board = il.compute_scoreboard(PRS, ["brand_new_metric"])
        assert board["brand_new_metric"]["status"] == "NOT MEASURED"

    def test_operator_input_path(self) -> None:
        board = il.compute_scoreboard(PRS, METRICS, cost_usd=50.0, agent_hours=10.0)
        assert board["cost_per_merged_pr_usd"] == {
            "value": 10.0,
            "status": "MEASURED",
            "source": "operator input",
        }
        assert board["prs_per_1k_usd"]["value"] == 100.0
        assert board["agent_hours_per_pr"]["value"] == 2.0
        assert board["agent_hours_per_pr"]["source"] == "operator input"
        assert board["scorer_weighted_pass_rate"]["status"] == "NOT MEASURED"

    def test_only_given_operator_input_is_computed(self) -> None:
        board = il.compute_scoreboard(PRS, METRICS, agent_hours=5.0)
        assert board["agent_hours_per_pr"]["status"] == "MEASURED"
        assert board["cost_per_merged_pr_usd"]["status"] == "NOT MEASURED"

    def test_zero_cost_gives_no_prs_per_1k(self) -> None:
        board = il.compute_scoreboard(PRS, METRICS, cost_usd=0.0)
        assert board["cost_per_merged_pr_usd"]["value"] == 0.0
        assert board["prs_per_1k_usd"]["status"] == "NOT MEASURED"

    def test_no_merged_prs_is_not_measured_not_zero(self) -> None:
        board = il.compute_scoreboard([], METRICS, cost_usd=5.0, agent_hours=1.0)
        for name in ("factory_share_of_merged_prs", "revert_rate"):
            assert board[name]["value"] is None
            assert board[name]["status"] == "NOT MEASURED"
        assert board["cost_per_merged_pr_usd"]["status"] == "NOT MEASURED"


class TestScoreboardCommand:
    def _patch(self, monkeypatch: pytest.MonkeyPatch, prs: list[dict], total: int) -> list[Any]:
        seen: list[Any] = []
        monkeypatch.setattr(il, "resolve_repo_params", lambda: SimpleNamespace(owner="o", repo="r"))

        def fetch(owner: str, repo: str, since: Any) -> tuple[list[dict], int]:
            seen.append(since)
            return prs, total

        monkeypatch.setattr(il, "fetch_merged_prs", fetch)
        return seen

    def test_default_window_and_output(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        seen = self._patch(monkeypatch, PRS, len(PRS))
        assert il.main(["scoreboard"]) == il.EXIT_OK
        out = json.loads(capsys.readouterr().out)
        assert out["window"]["days"] == 7
        assert out["window"]["start"] == seen[0].isoformat()
        assert out["merged_prs"] == 5
        assert out["truncated"] is False
        assert out["metrics"]["revert_rate"]["numerator"] == 2

    def test_days_override_cost_input_and_truncation(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self._patch(monkeypatch, PRS, 1200)
        code = il.main(["scoreboard", "--days", "30", "--cost-usd", "25", "--agent-hours", "5"])
        out = json.loads(capsys.readouterr().out)
        assert code == il.EXIT_OK
        assert out["window"]["days"] == 30
        assert out["truncated"] is True
        assert out["metrics"]["cost_per_merged_pr_usd"]["value"] == 5.0

    @pytest.mark.parametrize(
        "extra",
        [["--days", "0"], ["--cost-usd", "-1"], ["--agent-hours", "-2"]],
    )
    def test_invalid_inputs_exit_one(
        self, monkeypatch: pytest.MonkeyPatch, extra: list[str]
    ) -> None:
        self._patch(monkeypatch, PRS, len(PRS))
        assert il.main(["scoreboard", *extra]) == il.EXIT_LOGIC


class TestFetchMergedPrs:
    def test_pages_until_short_page(self, monkeypatch: pytest.MonkeyPatch) -> None:
        pages = [
            {"total_count": 101, "items": [{"title": str(i)} for i in range(100)]},
            {"total_count": 101, "items": [{"title": "last"}]},
        ]
        calls: list[list[str]] = []

        def fake_call(args: list[str]) -> dict:
            calls.append(args)
            return pages[len(calls) - 1]

        monkeypatch.setattr(il, "_gh_call", fake_call)
        items, total = il.fetch_merged_prs("o", "r", il.date(2026, 1, 1))
        assert (len(items), total, len(calls)) == (101, 101, 2)
        assert "merged%3A%3E%3D2026-01-01" in calls[0][1]
        assert "is%3Apr" in calls[0][1]

    def test_bad_shape_is_external_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(il, "_gh_call", lambda args: [])
        with pytest.raises(il.LoopError) as excinfo:
            il.fetch_merged_prs("o", "r", il.date(2026, 1, 1))
        assert excinfo.value.code == il.EXIT_EXTERNAL


class TestGhCall:
    def _run(self, monkeypatch: pytest.MonkeyPatch, returncode: int, out: str, err: str) -> None:
        monkeypatch.setattr(
            il,
            "_run_gh",
            lambda args, timeout=10: subprocess.CompletedProcess(args, returncode, out, err),
        )

    def test_success_parses_json(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run(monkeypatch, 0, '{"a": 1}', "")
        assert il._gh_call(["api", "x"]) == {"a": 1}

    def test_auth_failure_maps_to_four(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run(monkeypatch, 1, "", "HTTP 401: Bad credentials")
        with pytest.raises(il.LoopError) as excinfo:
            il._gh_call(["api", "x"])
        assert excinfo.value.code == il.EXIT_AUTH

    def test_other_failure_maps_to_three(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run(monkeypatch, 1, "", "HTTP 502")
        with pytest.raises(il.LoopError) as excinfo:
            il._gh_call(["api", "x"])
        assert excinfo.value.code == il.EXIT_EXTERNAL

    def test_invalid_json_maps_to_three(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._run(monkeypatch, 0, "not json", "")
        with pytest.raises(il.LoopError) as excinfo:
            il._gh_call(["api", "x"])
        assert excinfo.value.code == il.EXIT_EXTERNAL
