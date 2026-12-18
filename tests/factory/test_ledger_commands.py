"""The ledger and claim subcommands, with GitHub faked."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_github as github
from scripts.factory import loop_ledger
from scripts.factory.loop_core import EXIT_CONFIG, EXIT_LOGIC, EXIT_OK
from tests.factory.factory_helpers import (
    CYCLE_MARKER,
    LEDGER_TITLE,
    FakeGitHub,
    claim_comment,
    cycle_comment,
    ledger_comments,
    record,
    write_record,
)

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _fixed_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loop_ledger, "utc_now", lambda: NOW)


def _run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict]:
    code = cli.main(list(argv))
    return code, json.loads(capsys.readouterr().out)


class TestLedgerRead:
    def test_absent_ledger_reports_empty_state(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        FakeGitHub(monkeypatch, [], exists=False)
        code, out = _run(capsys, "ledger")
        assert code == EXIT_OK
        assert out == {
            "exists": False,
            "last_cycle": 0,
            "streak_without_pr": 0,
            "abort": False,
            "claimed_at": None,
            "claim_active": False,
        }

    def test_reads_existing_ledger(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        FakeGitHub(monkeypatch, ledger_comments("pr", "no-pr", "no-pr"))
        code, out = _run(capsys, "ledger")
        assert code == EXIT_OK
        assert out["exists"] is True
        assert (out["last_cycle"], out["streak_without_pr"], out["abort"]) == (3, 2, True)
        assert out["claim_active"] is False

    def test_reports_an_active_claim(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        comments = [*ledger_comments("pr"), claim_comment("2026-06-01T11:00:00+00:00")]
        FakeGitHub(monkeypatch, comments)
        _, out = _run(capsys, "ledger")
        assert out["claim_active"] is True
        assert out["claimed_at"] == "2026-06-01T11:00:00+00:00"

    def test_forged_aborted_record_does_not_abort(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        comments = [
            *ledger_comments("pr"),
            cycle_comment(record(2, "aborted"), 2, association="NONE"),
        ]
        FakeGitHub(monkeypatch, comments)
        _, out = _run(capsys, "ledger")
        assert out["abort"] is False
        assert out["last_cycle"] == 1
        assert out["untrusted_comments"] == [2]

    def test_forged_pr_record_does_not_reset_the_streak(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        comments = [
            *ledger_comments("no-pr", "no-pr"),
            cycle_comment(record(3, "pr"), 3, association="CONTRIBUTOR"),
        ]
        FakeGitHub(monkeypatch, comments)
        _, out = _run(capsys, "ledger")
        assert (out["last_cycle"], out["streak_without_pr"], out["abort"]) == (2, 2, True)

    def test_forged_claim_does_not_block_the_loop(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        comments = [claim_comment("2026-06-01T11:59:00+00:00", association="NONE")]
        FakeGitHub(monkeypatch, comments)
        _, out = _run(capsys, "ledger")
        assert out["claim_active"] is False

    def test_closed_ledger_exits_one(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        FakeGitHub(monkeypatch, [], state="closed")
        code, out = _run(capsys, "ledger")
        assert code == EXIT_LOGIC
        assert "closed" in out["error"]

    def test_dry_run_without_append_is_rejected(self) -> None:
        assert cli.main(["ledger", "--dry-run"]) == EXIT_LOGIC


class TestLedgerAppend:
    def test_refuses_wrong_cycle_number(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        fake = FakeGitHub(monkeypatch, ledger_comments("pr"))
        path = write_record(tmp_path, record(3, "pr"))
        code, out = _run(capsys, "ledger", "--append", str(path))
        assert code == EXIT_LOGIC
        assert "last_cycle + 1" in out["error"]
        assert fake.posted == []

    def test_refuses_the_same_cycle_again(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        fake = FakeGitHub(monkeypatch, ledger_comments("pr"))
        path = write_record(tmp_path, record(1, "pr"))
        assert cli.main(["ledger", "--append", str(path)]) == EXIT_LOGIC
        assert fake.posted == []

    def test_forged_record_does_not_move_last_cycle(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        comments = [*ledger_comments("pr"), cycle_comment(record(2, "pr"), 2, association="NONE")]
        fake = FakeGitHub(monkeypatch, comments)
        path = write_record(tmp_path, record(2, "no-pr"))
        assert cli.main(["ledger", "--append", str(path)]) == EXIT_OK
        assert len(fake.posted) == 1

    def test_rejects_invalid_record_before_any_network(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        def boom() -> None:
            raise AssertionError("network touched")

        monkeypatch.setattr(github, "resolve_repo_params", boom)
        path = write_record(tmp_path, record(1, "mystery"))
        assert cli.main(["ledger", "--append", str(path)]) == EXIT_LOGIC

    @pytest.mark.parametrize(
        "bad", [record(1, "pr", prs=[]), record(1, "no-pr", prs=["x"]), record(1, "no-op")]
    )
    def test_rejects_pr_rule_and_no_op_records(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, bad: dict
    ) -> None:
        fake = FakeGitHub(monkeypatch, [])
        assert cli.main(["ledger", "--append", str(write_record(tmp_path, bad))]) == EXIT_LOGIC
        assert fake.posted == []

    def test_missing_file_is_config_error(self, tmp_path: Path) -> None:
        assert cli.main(["ledger", "--append", str(tmp_path / "none.json")]) == EXIT_CONFIG

    @pytest.mark.parametrize("text", ["{oops", '{"cycle": NaN}'])
    def test_bad_json_is_logic_error(self, tmp_path: Path, text: str) -> None:
        path = tmp_path / "r.json"
        path.write_text(text, encoding="utf-8")
        assert cli.main(["ledger", "--append", str(path)]) == EXIT_LOGIC

    def test_dry_run_posts_and_creates_nothing(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        fake = FakeGitHub(monkeypatch, [], exists=False)
        path = write_record(tmp_path, record(1, "pr"))
        code, out = _run(capsys, "ledger", "--append", str(path), "--dry-run")
        assert code == EXIT_OK
        assert out["dry_run"] is True
        assert out["would_create_issue"] is True
        assert out["comment"].startswith(f"{CYCLE_MARKER}\n```json\n")
        assert (fake.posted, fake.labels, fake.created) == ([], [], [])

    def test_creates_label_issue_and_posts(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        fake = FakeGitHub(monkeypatch, [], exists=False)
        path = write_record(tmp_path, record(1, "pr"))
        code, out = _run(capsys, "ledger", "--append", str(path))
        assert code == EXIT_OK
        assert out["posted"] is True
        assert out["created_issue"] is True
        assert fake.labels == ["factory-loop"]
        assert fake.created == [LEDGER_TITLE]
        number, body = fake.posted[0]
        assert number == 7
        assert body.startswith(f"{CYCLE_MARKER}\n```json\n")
        assert json.loads(body.split("```json\n")[1].rsplit("\n```", 1)[0])["cycle"] == 1

    def test_output_includes_the_ledger_state_after_the_append(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        FakeGitHub(monkeypatch, ledger_comments("no-pr"))
        path = write_record(tmp_path, record(2, "no-pr"))
        code, out = _run(capsys, "ledger", "--append", str(path))
        assert code == EXIT_OK
        assert out["ledger"] == {"last_cycle": 2, "streak_without_pr": 2, "abort": True}


class TestClaim:
    def test_posts_a_claim_comment(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        fake = FakeGitHub(monkeypatch, ledger_comments("pr"))
        code, out = _run(capsys, "claim")
        assert code == EXIT_OK
        assert out["claimed"] is True
        assert out["started_at"] == "2026-06-01T12:00:00+00:00"
        number, body = fake.posted[0]
        assert number == 7
        assert body.startswith("<!-- factory-loop:claim -->\n```json\n")
        payload = json.loads(body.split("```json\n")[1].rsplit("\n```", 1)[0])
        assert payload == {"started_at": "2026-06-01T12:00:00+00:00"}

    def test_creates_the_ledger_when_missing(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        fake = FakeGitHub(monkeypatch, [], exists=False)
        code, out = _run(capsys, "claim")
        assert code == EXIT_OK
        assert out["created_issue"] is True
        assert fake.labels == ["factory-loop"]
        assert len(fake.posted) == 1

    def test_dry_run_posts_nothing(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        fake = FakeGitHub(monkeypatch, [], exists=False)
        code, out = _run(capsys, "claim", "--dry-run")
        assert code == EXIT_OK
        assert out["dry_run"] is True
        assert out["would_create_issue"] is True
        assert "<!-- factory-loop:claim -->" in out["comment"]
        assert (fake.posted, fake.labels, fake.created) == ([], [], [])

    def test_refuses_while_a_claim_is_active(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        comments = [*ledger_comments("pr"), claim_comment("2026-06-01T11:00:00+00:00")]
        fake = FakeGitHub(monkeypatch, comments)
        code, out = _run(capsys, "claim")
        assert code == EXIT_LOGIC
        assert "still active" in out["error"]
        assert fake.posted == []

    def test_a_stale_claim_does_not_block(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        comments = [claim_comment("2026-06-01T02:00:00+00:00")]
        fake = FakeGitHub(monkeypatch, comments)
        code, _ = _run(capsys, "claim")
        assert code == EXIT_OK
        assert len(fake.posted) == 1
