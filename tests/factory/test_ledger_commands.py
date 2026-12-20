"""The ledger and claim subcommands, with GitHub faked."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_github as github
from scripts.factory import loop_ledger
from scripts.factory.loop_core import (
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    EXIT_LOGIC,
    EXIT_OK,
    CycleRecord,
    JsonObject,
)
from tests.factory.factory_helpers import (
    CYCLE_MARKER,
    FIRST_POSTED_ID,
    LEDGER_TITLE,
    FakeGitHub,
    check_contains,
    check_equal,
    check_flag,
    claim_comment,
    cycle_comment,
    ledger_comments,
    pr_record,
    printed,
    record,
    record_with,
    write_record,
)

if TYPE_CHECKING:
    from pathlib import Path

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
CLAIM_ISO = "2026-06-01T11:00:00+00:00"
CLAIM_PREFIX = "<!-- factory-loop:claim -->\n```json\n"
LEDGER_ISSUE = 7


@pytest.fixture(autouse=True)
def _fixed_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loop_ledger, "utc_now", lambda: NOW)


def _run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, JsonObject]:
    code = cli.main(list(argv))
    return code, printed(capsys)


def _payload(body: str) -> JsonObject:
    return cast("JsonObject", json.loads(body.split("```json\n")[1].rsplit("\n```", 1)[0]))


def _error(out: JsonObject) -> str:
    return str(out["error"])


def test_absent_ledger_reports_empty_state(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeGitHub(monkeypatch, [], exists=False)
    code, out = _run(capsys, "ledger")
    check_equal(code, EXIT_OK, "exit code")
    check_equal(
        out,
        {
            "exists": False,
            "last_cycle": 0,
            "streak_without_pr": 0,
            "abort": False,
            "claimed_at": None,
            "claim_active": False,
            "pending_live_checks": [],
            "orphaned_claims": {"count": 0, "claimed_at": []},
            "unrecorded_merges": [],
            "unmarked_merges": [],
        },
        "state",
    )


def test_reads_existing_ledger(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeGitHub(monkeypatch, ledger_comments("pr", "no-pr", "no-pr"))
    code, out = _run(capsys, "ledger")
    check_equal(code, EXIT_OK, "exit code")
    check_flag(out["exists"], "exists", expected=True)
    check_equal([out["last_cycle"], out["streak_without_pr"], out["abort"]], [3, 2, True], "state")
    check_flag(out["claim_active"], "claim_active", expected=False)


@pytest.mark.parametrize(
    "unusable_run_id",
    ["run:thread:import%3Acodex%3Aprivate:ordinal:1", "run:thread:example:ordinal:2\n"],
)
def test_exports_outcomes_for_trusted_public_router_run_ids(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], unusable_run_id: str
) -> None:
    tracked = record(1, "no-pr")
    tracked["t3_run_id"] = "run:thread:example:ordinal:1"
    unlinked = record(2, "no-pr")
    unlinked["t3_run_id"] = unusable_run_id
    FakeGitHub(monkeypatch, [cycle_comment(tracked, 1), cycle_comment(unlinked, 2)])
    code, out = _run(capsys, "ledger", "--router-receipts")
    check_equal(code, EXIT_OK, "exit code")
    check_equal(
        out,
        {"receipts": [{"asserted_run_id": tracked["t3_run_id"], "cycle": 1, "outcome": "no-pr"}]},
        "trusted receipts",
    )
    _, state = _run(capsys, "ledger")
    check_equal(state["last_cycle"], 2, "cycle with an invalid optional run reference")


def test_reports_an_active_claim(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeGitHub(monkeypatch, [*ledger_comments("pr"), claim_comment(CLAIM_ISO)])
    _, out = _run(capsys, "ledger")
    check_flag(out["claim_active"], "claim_active", expected=True)
    check_equal(out["claimed_at"], CLAIM_ISO, "claimed_at")


def test_forged_aborted_record_does_not_abort(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    comments = [*ledger_comments("pr"), cycle_comment(record(2, "aborted"), 2, association="NONE")]
    FakeGitHub(monkeypatch, comments)
    _, out = _run(capsys, "ledger")
    check_flag(out["abort"], "abort", expected=False)
    check_equal(out["last_cycle"], 1, "last_cycle")
    check_equal(out["untrusted_comments"], [2], "untrusted_comments")


def test_forged_pr_record_does_not_reset_the_streak(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    comments = [
        *ledger_comments("no-pr", "no-pr"),
        cycle_comment(record(3, "pr"), 3, association="CONTRIBUTOR"),
    ]
    FakeGitHub(monkeypatch, comments)
    _, out = _run(capsys, "ledger")
    check_equal([out["last_cycle"], out["streak_without_pr"], out["abort"]], [2, 2, True], "state")


def test_forged_claim_does_not_block_the_loop(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeGitHub(monkeypatch, [claim_comment("2026-06-01T11:59:00+00:00", association="NONE")])
    _, out = _run(capsys, "ledger")
    check_flag(out["claim_active"], "claim_active", expected=False)


def test_closed_ledger_exits_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeGitHub(monkeypatch, [], state="closed")
    code, out = _run(capsys, "ledger")
    check_equal(code, EXIT_LOGIC, "exit code")
    check_contains(_error(out), "closed")


def test_dry_run_without_append_is_rejected() -> None:
    check_equal(cli.main(["ledger", "--dry-run"]), EXIT_CONFIG, "exit code")


def test_refuses_wrong_cycle_number(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeGitHub(monkeypatch, ledger_comments("pr"))
    path = write_record(tmp_path, pr_record(3))
    code, out = _run(capsys, "ledger", "--append", str(path))
    check_equal(code, EXIT_LOGIC, "exit code")
    check_contains(_error(out), "last_cycle + 1")
    check_equal(fake.posted, [], "posted")


def test_refuses_the_same_cycle_again(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake = FakeGitHub(monkeypatch, ledger_comments("pr"))
    path = write_record(tmp_path, pr_record(1))
    check_equal(cli.main(["ledger", "--append", str(path)]), EXIT_LOGIC, "exit code")
    check_equal(fake.posted, [], "posted")


def test_forged_record_does_not_move_last_cycle(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    comments = [*ledger_comments("pr"), cycle_comment(record(2, "pr"), 2, association="NONE")]
    fake = FakeGitHub(monkeypatch, comments)
    path = write_record(tmp_path, record(2, "no-pr"))
    check_equal(cli.main(["ledger", "--append", str(path)]), EXIT_OK, "exit code")
    check_equal(len(fake.posted), 1, "posted count")


def test_rejects_invalid_record_before_any_network(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def boom() -> None:
        pytest.fail("network touched")

    monkeypatch.setattr(github, "resolve_repo_params", boom)
    path = write_record(tmp_path, record(1, "mystery"))
    check_equal(cli.main(["ledger", "--append", str(path)]), EXIT_LOGIC, "exit code")


@pytest.mark.parametrize(
    "bad", [record_with(1, "pr", []), record_with(1, "no-pr", ["x"]), record(1, "no-op")]
)
def test_rejects_pr_rule_and_no_op_records(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, bad: CycleRecord
) -> None:
    fake = FakeGitHub(monkeypatch, [])
    code = cli.main(["ledger", "--append", str(write_record(tmp_path, bad))])
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(fake.posted, [], "posted")


def test_missing_file_is_config_error(tmp_path: Path) -> None:
    code = cli.main(["ledger", "--append", str(tmp_path / "none.json")])
    check_equal(code, EXIT_CONFIG, "exit code")


@pytest.mark.parametrize("text", ["{oops", '{"cycle": NaN}'])
def test_bad_json_is_logic_error(tmp_path: Path, text: str) -> None:
    path = tmp_path / "r.json"
    path.write_text(text, encoding="utf-8")
    check_equal(cli.main(["ledger", "--append", str(path)]), EXIT_LOGIC, "exit code")


def test_dry_run_posts_and_creates_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeGitHub(monkeypatch, [], exists=False)
    path = write_record(tmp_path, pr_record(1))
    code, out = _run(capsys, "ledger", "--append", str(path), "--dry-run")
    check_equal(code, EXIT_OK, "exit code")
    check_flag(out["dry_run"], "dry_run", expected=True)
    check_flag(out["would_create_issue"], "would_create_issue", expected=True)
    check_flag(
        str(out["comment"]).startswith(f"{CYCLE_MARKER}\n```json\n"), "comment head", expected=True
    )
    check_equal([fake.posted, fake.labels, fake.created], [[], [], []], "side effects")


def test_creates_label_issue_and_posts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeGitHub(monkeypatch, [], exists=False)
    path = write_record(tmp_path, pr_record(1))
    code, out = _run(capsys, "ledger", "--append", str(path))
    check_equal(code, EXIT_OK, "exit code")
    check_flag(out["posted"], "posted", expected=True)
    check_flag(out["created_issue"], "created_issue", expected=True)
    check_equal(fake.labels, ["factory-loop"], "labels")
    check_equal(fake.created, [LEDGER_TITLE], "created")
    number, body = fake.posted[0]
    check_equal(number, LEDGER_ISSUE, "issue number")
    check_flag(body.startswith(f"{CYCLE_MARKER}\n```json\n"), "comment head", expected=True)
    check_equal(_payload(body)["cycle"], 1, "cycle")


def test_output_includes_the_ledger_state_after_the_append(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeGitHub(monkeypatch, ledger_comments("no-pr"))
    path = write_record(tmp_path, record(2, "no-pr"))
    code, out = _run(capsys, "ledger", "--append", str(path))
    check_equal(code, EXIT_OK, "exit code")
    check_equal(
        out["ledger"], {"last_cycle": 2, "streak_without_pr": 2, "abort": True}, "ledger state"
    )


def test_append_keeps_run_receipt_with_older_pinned_blueprint(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, blueprint_dir: Path
) -> None:
    blueprint = blueprint_dir / "blueprint.yaml"
    text = blueprint.read_text(encoding="utf-8")
    blueprint.write_text(text.replace("    t3_run_id: str?\n", ""), encoding="utf-8")
    entry = record(1, "no-pr")
    entry["t3_run_id"] = "run:thread:example:ordinal:1"
    path = write_record(tmp_path, entry)
    fake = FakeGitHub(monkeypatch, [claim_comment(CLAIM_ISO)])
    code = cli.main(
        ["ledger", "--blueprint", str(blueprint), "--append", str(path), "--claim-at", CLAIM_ISO]
    )
    check_equal(code, EXIT_OK, "exit code")
    [(_, body)] = fake.posted
    check_equal(_payload(body)["t3_run_id"], entry["t3_run_id"], "persisted run receipt")


def test_claim_posts_a_claim_comment(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeGitHub(monkeypatch, ledger_comments("pr"))
    code, out = _run(capsys, "claim")
    check_equal(code, EXIT_OK, "exit code")
    check_flag(out["claimed"], "claimed", expected=True)
    check_equal(out["started_at"], "2026-06-01T12:00:00+00:00", "started_at")
    number, body = fake.posted[0]
    check_equal(number, LEDGER_ISSUE, "issue number")
    check_flag(body.startswith(CLAIM_PREFIX), "comment head", expected=True)
    check_equal(_payload(body), {"started_at": "2026-06-01T12:00:00+00:00"}, "payload")


def test_claim_creates_the_ledger_when_missing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeGitHub(monkeypatch, [], exists=False)
    code, out = _run(capsys, "claim")
    check_equal(code, EXIT_OK, "exit code")
    check_flag(out["created_issue"], "created_issue", expected=True)
    check_equal(fake.labels, ["factory-loop"], "labels")
    check_equal(len(fake.posted), 1, "posted count")


def test_claim_dry_run_posts_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeGitHub(monkeypatch, [], exists=False)
    code, out = _run(capsys, "claim", "--dry-run")
    check_equal(code, EXIT_OK, "exit code")
    check_flag(out["dry_run"], "dry_run", expected=True)
    check_flag(out["would_create_issue"], "would_create_issue", expected=True)
    check_contains(str(out["comment"]), "<!-- factory-loop:claim -->")
    check_equal([fake.posted, fake.labels, fake.created], [[], [], []], "side effects")


def test_claim_refused_while_a_claim_is_active(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeGitHub(monkeypatch, [*ledger_comments("pr"), claim_comment(CLAIM_ISO)])
    code, out = _run(capsys, "claim")
    check_equal(code, EXIT_LOGIC, "exit code")
    check_contains(_error(out), "still active")
    check_equal(fake.posted, [], "posted")


def test_a_stale_claim_does_not_block(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeGitHub(monkeypatch, [claim_comment("2026-06-01T02:00:00+00:00")])
    code, _ = _run(capsys, "claim")
    check_equal(code, EXIT_OK, "exit code")
    check_equal(len(fake.posted), 1, "posted count")


RIVAL_ID = 500
RIVAL_CLAIM = "2026-06-01T11:59:30+00:00"


def test_a_claim_that_lost_the_race_exits_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeGitHub(monkeypatch, ledger_comments("pr"))
    fake.rival_before_post = claim_comment(RIVAL_CLAIM, RIVAL_ID)
    code, out = _run(capsys, "claim")
    check_equal(code, EXIT_LOGIC, "exit code")
    check_contains(_error(out), "another run claimed this cycle first")
    check_equal(len(fake.posted), 1, "this run did post once")


def test_a_claim_that_won_the_race_is_kept(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeGitHub(monkeypatch, ledger_comments("pr"))
    fake.rival_after_post = claim_comment(RIVAL_CLAIM, RIVAL_ID)
    code, out = _run(capsys, "claim")
    check_equal(code, EXIT_OK, "exit code")
    check_flag(out["claimed"], "claimed", expected=True)
    check_equal(out["comment_id"], FIRST_POSTED_ID + 1, "comment id")


def test_a_rival_claim_from_an_untrusted_author_is_ignored(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeGitHub(monkeypatch, ledger_comments("pr"))
    fake.rival_before_post = claim_comment(RIVAL_CLAIM, RIVAL_ID, association="NONE")
    code, _ = _run(capsys, "claim")
    check_equal(code, EXIT_OK, "exit code")


def test_a_stale_rival_claim_does_not_beat_a_fresh_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeGitHub(monkeypatch, ledger_comments("pr"))
    fake.rival_before_post = claim_comment("2026-06-01T02:00:00+00:00", RIVAL_ID)
    code, _ = _run(capsys, "claim")
    check_equal(code, EXIT_OK, "exit code")


def test_a_claim_without_a_comment_id_is_an_external_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeGitHub(monkeypatch, ledger_comments("pr"))
    monkeypatch.setattr(github, "create_issue_comment", lambda _o, _r, _n, _b: {})
    code, out = _run(capsys, "claim")
    check_equal(code, EXIT_EXTERNAL, "exit code")
    check_contains(_error(out), "did not return the id")
