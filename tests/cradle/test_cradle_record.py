"""Tests for the Cradle run record format (issue #8534)."""

from __future__ import annotations

import errno
import json
import os
from typing import TYPE_CHECKING

import pytest

from scripts.cradle.__main__ import main
from scripts.cradle.record import (
    SCHEMA_PATH,
    SCHEMA_VERSION,
    STORE,
    RecordError,
    dump,
    load,
    problems,
)
from tests.cradle.cradle_helpers import make_action, make_record, make_result
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.cradle.record import Record
    from scripts.friction_judge.schema import JsonValue

EXAMPLES = sorted((STORE / "fixtures").glob("*.json"))
REFUSED_ROW = make_record()["requests"][0] | {"http_status": 529}
NO_TOKENS = make_record()["usage"] | {
    "input_tokens": 0,
    "output_tokens": 0,
    "cache_read_tokens": 0,
    "cache_write_tokens": 0,
}


def test_the_store_has_an_example() -> None:
    expect(EXAMPLES, "no example record is committed")


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda path: path.stem)
def test_each_committed_example_is_valid(path: Path) -> None:
    record = load(path)
    expect(record["actions"], "the example shows no action")
    expect("/home/" not in json.dumps(record).replace("/home/worker", ""), "a host path is shown")


def test_a_full_record_is_valid() -> None:
    expect_equal(problems(make_record()), [])


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"schema_version": 2}, "schema_version"),
        ({"status": "passed"}, "status"),
        ({"extra": 1}, "extra"),
        ({"source": {"repo": "owner/name"}}, "source"),
        ({"source": {"repo": "owner/name", "issue": 1, "case_id": "x"}}, "source"),
        ({"started_at": "2026-12-28"}, "started_at"),
        ({"started_at": "2026-12-28T02:00:00Z"}, "ended_at is before started_at"),
        ({"final_message": None}, "final_message is null and unmeasured gives no reason"),
        ({"unmeasured": {"final_message": "x"}}, "unmeasured names final_message"),
        ({"actions": [make_action(1)]}, "actions[0].index is 1"),
        ({"actions": [make_action(0), make_action(1, id="toolu_0")]}, "two actions share one id"),
        ({"actions": [make_action(exit_code=None)]}, "exit_code and exit_code_source disagree"),
        ({"actions": [make_action(exit_code_source="unknown")]}, "exit_code and exit_code_source"),
        ({"actions": [make_action(exit_code=7)]}, "only the exit code 0 can be inferred"),
        ({"actions": [make_action(denied=True)]}, "denied_evidence disagree"),
        ({"actions": [make_action(denied_by="network")]}, "denied_evidence disagree"),
        ({"actions": [make_action(denied_evidence="x")]}, "denied_evidence disagree"),
        ({"actions": [make_action(is_error=True)]}, "a failed action has no inferred exit code"),
        ({"actions": [make_action(id="main")]}, "an action has the id main"),
        ({"actions": [make_action(actor="toolu_9")]}, "no earlier action started the actor"),
        ({"actions": [make_action(actor="toolu_0")]}, "no earlier action started the actor"),
        (
            {"actions": [make_action(actor="toolu_1"), make_action(1)]},
            "actions[0]: no earlier action started the actor toolu_1",
        ),
        ({"ended_at": "2026-02-30T01:00:00Z"}, "ended_at is not a real time"),
        ({"started_at": "2026-12-28T25:00:00Z"}, "started_at is not a real time"),
        ({"result": make_result("not base64")}, "result.diff is not base64"),
        ({"result": make_result("\u00e9")}, "result.diff is not base64"),
    ],
)
def test_a_broken_record_names_its_problem(change: Record, message: str) -> None:
    found = problems(make_record(**change))
    expect(any(message in problem for problem in found), f"{message!r} is not in {found}")


@pytest.mark.parametrize("value", [None, [], "text", 3])
def test_a_value_that_is_no_object_is_not_a_record(value: JsonValue) -> None:
    expect(problems(value), "accepted")


@pytest.mark.parametrize("number", [float("nan"), float("inf")])
def test_a_number_that_json_lacks_is_refused_at_every_depth(number: float) -> None:
    for record in (
        make_record(actions=[make_action(input={"deep": [number]})]),
        make_record(usage=make_record()["usage"] | {"cost_usd": number}),
    ):
        expect("no form in JSON" in "".join(problems(record)), "the number passed")


def test_a_number_too_large_for_a_float_does_not_load(tmp_path: Path) -> None:
    path = tmp_path / "one.json"
    dump(make_record(), path)
    text = path.read_text(encoding="utf-8").replace('"wall_seconds": 1.5', '"wall_seconds": 1e400')
    path.write_text(text, encoding="utf-8")
    with pytest.raises(RecordError, match="no form in JSON"):
        load(path)


def test_the_token_totals_are_the_sums_of_the_answered_requests() -> None:
    record = make_record()
    row = record["requests"][0]
    record["requests"].append(row | {"index": 1, "http_status": 529})
    expect_equal(problems(record), [])
    record["requests"].append(row | {"index": 2})
    found = problems(record)
    expect_equal(len(found), 4)
    expect("usage.input_tokens is 1, and the answered requests add up to 2" in found, str(found))


@pytest.mark.parametrize("requests", [[], [REFUSED_ROW]], ids=["none", "refused"])
def test_totals_with_no_answered_request_are_zero(requests: list[JsonValue]) -> None:
    found = problems(make_record(requests=requests))
    expect_equal(len(found), 4)
    expect("usage.input_tokens is 1, and the answered requests add up to 0" in found, str(found))
    expect_equal(problems(make_record(requests=requests, usage=NO_TOKENS)), [])


def test_a_total_is_null_when_an_answered_request_has_no_count() -> None:
    record = make_record(unmeasured={"requests[].input_tokens": "the reply was cut"})
    record["requests"][0]["input_tokens"] = None
    expect_equal(
        problems(record), ["usage.input_tokens is 1, and an answered request has no count"]
    )
    record["usage"]["input_tokens"] = None
    record["unmeasured"]["usage.input_tokens"] = "the reply was cut"
    expect_equal(problems(record), [])


@pytest.mark.parametrize("diff", ["", "ZGlmZg=="])
def test_a_diff_that_decodes_is_valid(diff: str) -> None:
    expect_equal(problems(make_record(result=make_result(diff))), [])


def test_an_action_of_a_subagent_comes_after_the_action_that_started_it() -> None:
    record = make_record(actions=[make_action(), make_action(1, actor="toolu_0")])
    expect_equal(problems(record), [])


def test_a_null_with_a_reason_is_valid_and_is_not_a_zero() -> None:
    record = make_record(unmeasured={"usage.cost_usd": "the run was killed"})
    record["usage"]["cost_usd"] = None
    expect_equal(problems(record), [])


def test_one_reason_covers_the_same_null_in_every_request() -> None:
    rows = [REFUSED_ROW | {"index": index, "output_tokens": None} for index in range(2)]
    record = make_record(requests=rows, usage=NO_TOKENS)
    expect(problems(record), "a null in a request row needs a reason")
    record["unmeasured"] = {"requests[].output_tokens": "the reply ended early"}
    expect_equal(problems(record), [])


def test_an_action_explains_its_own_missing_exit_code() -> None:
    read = make_action(tool="Read", exit_code=None, exit_code_source="not_applicable")
    expect_equal(problems(make_record(actions=[read])), [])


def test_dump_and_load_return_the_same_record(tmp_path: Path) -> None:
    record = make_record(final_message="line one\u2028line two \u00e9")
    dump(record, tmp_path / "new" / "one.json")
    expect_equal(load(tmp_path / "new" / "one.json"), record)


def test_dump_writes_no_invalid_record(tmp_path: Path) -> None:
    with pytest.raises(RecordError, match="status"):
        dump(make_record(status="passed"), tmp_path / "one.json")
    expect(not (tmp_path / "one.json").exists(), "an invalid record was written")


@pytest.mark.parametrize("raw", [b"", b"{", b"\xff\xfe", b"[" * 200_000])
def test_a_file_that_is_not_json_is_an_error(tmp_path: Path, raw: bytes) -> None:
    path = tmp_path / "one.json"
    path.write_bytes(raw)
    with pytest.raises(RecordError, match="cannot read"):
        load(path)


def test_validate_reports_each_outcome(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good, bad = tmp_path / "good.json", tmp_path / "bad.json"
    dump(make_record(), good)
    bad.write_text("{}", encoding="utf-8")
    expect_equal(main(["validate", str(good)]), 0)
    expect("valid: " in capsys.readouterr().out, "the valid file is not named")
    expect_equal(main(["validate", str(bad), str(good)]), 1)
    shown = capsys.readouterr()
    expect_equal(("bad.json" in shown.err, "good.json" in shown.out), (True, True))


@pytest.mark.parametrize("name", ["none.json", ""], ids=["missing", "folder"])
def test_validate_tells_a_file_that_does_not_open_from_an_invalid_record(
    tmp_path: Path, name: str
) -> None:
    good, bad = tmp_path / "good.json", tmp_path / "bad.json"
    dump(make_record(), good)
    bad.write_text("not JSON", encoding="utf-8")
    expect_equal(main(["validate", str(bad)]), 1)
    expect_equal(main(["validate", str(tmp_path / name), str(bad), str(good)]), 2)
    with pytest.raises(OSError, match="Errno"):
        load(tmp_path / name)


def test_half_an_emoji_does_not_lose_the_record(tmp_path: Path) -> None:
    path = tmp_path / "one.json"
    dump(make_record(actions=[make_action(output="cut \ud83d")], final_message="caf\u00e9"), path)
    record = load(path)
    expect_equal((record["actions"][0]["output"], record["final_message"]), ("cut ?", "caf\u00e9"))
    dump(make_record(final_message="cut \ud83d"), path)
    expect_equal(load(path)["final_message"], "cut ?")


def test_half_an_emoji_in_an_id_or_an_input_is_kept(tmp_path: Path) -> None:
    path = tmp_path / "one.json"
    cut = make_action(id="\ud83d", input={"key \ud83d": "a", "key ?": "b"})
    dump(make_record(actions=[cut, make_action(1, id="?")]), path)
    actions = load(path)["actions"]
    expect_equal([action["id"] for action in actions], ["\ud83d", "?"])
    expect_equal(actions[0]["input"], {"key \ud83d": "a", "key ?": "b"})


@pytest.mark.parametrize(
    "action",
    [
        make_action(id="\ud83d\ude00"),
        make_action(input={"\ud83d\ude00": "a", "\U0001f600": "b"}),
        make_action(input={"text": ["\ud83d\ude00"]}),
    ],
    ids=["id", "key", "value"],
)
def test_a_record_that_json_would_change_is_not_written(tmp_path: Path, action: Record) -> None:
    path = tmp_path / "one.json"
    record = make_record(actions=[action, make_action(1, id="\U0001f600")])
    expect_equal(problems(record), [])
    with pytest.raises(RecordError, match="does not give the same record back"):
        dump(record, path)
    expect(not path.exists(), "the changed record is on disk")


def test_a_write_that_fails_leaves_the_older_record_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "one.json"
    dump(make_record(final_message="older"), path)

    def full(*_: str | Path) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(os, "replace", full)
    with pytest.raises(OSError, match="No space"):
        dump(make_record(final_message="newer"), path)
    expect_equal(load(path)["final_message"], "older")
    expect_equal([held.name for held in tmp_path.iterdir()], ["one.json"])


def test_a_diff_that_utf8_cannot_hold_is_refused(tmp_path: Path) -> None:
    result = make_result("\udcff") | {"diff_encoding": "utf-8"}
    found = problems(make_record(result=result))
    expect_equal(len(found), 1)
    expect(found[0].startswith("result.diff is not utf-8: "), str(found))
    with pytest.raises(RecordError, match="not utf-8"):
        dump(make_record(result=result), tmp_path / "one.json")
    expect_equal(problems(make_record(result=result | {"diff": "caf\u00e9"})), [])


@pytest.mark.parametrize(
    ("part", "name"),
    [
        ("subject", "harness_version"),
        ("inputs", "tools"),
        ("inputs", "skills"),
        ("result", "tree_sha"),
        ("usage", "cost_usd"),
    ],
)
def test_a_null_inside_an_object_needs_a_reason(part: str, name: str) -> None:
    held = {part: make_record()[part] | {name: None}}
    expect_equal(
        problems(make_record(**held)), [f"{part}.{name} is null and unmeasured gives no reason"]
    )
    expect_equal(problems(make_record(**held, unmeasured={f"{part}.{name}": "why"})), [])


@pytest.mark.parametrize(
    ("part", "row", "name"),
    [
        (
            "compactions",
            {"before_action": 0, "trigger": "auto", "tokens_before": 9},
            "tokens_before",
        ),
        ("requests", REFUSED_ROW, "http_status"),
        ("requests", REFUSED_ROW, "output_tokens"),
    ],
)
def test_a_null_in_a_row_needs_a_reason(part: str, row: Record, name: str) -> None:
    idle: Record = {"requests": [], "usage": NO_TOKENS}
    measured: Record = idle | {part: [row]}
    held: Record = idle | {part: [row | {name: None}]}
    expect_equal(problems(make_record(**measured)), [])
    expect_equal(
        problems(make_record(**held)), [f"{part}[].{name} is null and unmeasured gives no reason"]
    )
    expect_equal(problems(make_record(**held, unmeasured={f"{part}[].{name}": "why"})), [])


def test_a_subagent_names_the_action_that_started_it() -> None:
    actions: list[JsonValue] = [make_action(0), make_action(1, actor="toolu_0")]
    expect_equal(problems(make_record(actions=actions)), [])


def test_a_number_that_json_does_not_have_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "one.json"
    usage = make_record()["usage"] | {"cost_usd": float("nan")}
    with pytest.raises(RecordError):
        dump(make_record(usage=usage), path)
    path.write_text(json.dumps(make_record(usage=usage)), encoding="utf-8")
    with pytest.raises(RecordError, match="NaN"):
        load(path)


def test_a_record_has_one_line_for_each_action(tmp_path: Path) -> None:
    path = tmp_path / "one.json"
    record = make_record(actions=[make_action(0, output="a\nb"), make_action(1)])
    dump(record, path)
    lines = path.read_text(encoding="utf-8").split("\n")
    expect_equal([line.count('"exit_code":') for line in lines if "exit_code" in line], [1, 1])
    expect_equal(load(path), record)


def test_the_code_and_the_schema_name_one_version() -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    expect_equal(schema["properties"]["schema_version"]["const"], SCHEMA_VERSION)
