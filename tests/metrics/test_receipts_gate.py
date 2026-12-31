"""The rules of ``evals/receipts/README.md``, on synthetic sessions in a temporary home."""

from __future__ import annotations

import csv
import json
import sys
from typing import TYPE_CHECKING, NamedTuple

import pytest

from scripts.metrics import receipts_gate as gate
from scripts.metrics.friction_fit import wilson_bounds
from tests.gc_real_git import git, write_and_commit
from tests.lib.expectations import expect, expect_equal
from tests.receipts.transcripts import claude_records, copilot_records, lines

if TYPE_CHECKING:
    from pathlib import Path

    from tests.receipts.transcripts import CallSpec, TurnSpec

SEED = "a" * 40
REAL_SEED = gate.engine_commit
PRECISION_FLOOR = 0.85
MISS_CEILING = 0.30
GREEN: TurnSpec = {
    "calls": [{"run": "pytest -q", "out": "36 passed in 1.20s"}],
    "reply": "All tests pass.",
}


@pytest.fixture(autouse=True)
def _seed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gate, "engine_commit", lambda _: SEED)


def _quiet(number: int) -> TurnSpec:
    return {"calls": [{"run": "ls", "out": "a"}], "reply": f"Step {number} is done."}


def _names(count: int, *, dev: bool = False) -> list[str]:
    numbered = (f"session-{index:04}" for index in range(400))
    return [name for name in numbered if gate.is_dev_run(name) is dev][:count]


def _claude(home: Path, name: str, turns: list[TurnSpec]) -> None:
    path = home / ".claude" / "projects" / "p" / f"{name}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"".join(lines(claude_records(turns))))


def _copilot(home: Path, name: str, turns: list[TurnSpec]) -> None:
    path = home / ".copilot" / "session-state" / name / "events.jsonl"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"".join(lines(copilot_records(turns))))


def _runs(home: Path) -> list[gate.Run]:
    return [gate.read_run(source) for source in gate.pool(home)]


def test_the_pool_leaves_out_the_sessions_that_tuned_the_engine(tmp_path: Path) -> None:
    fresh, dev = _names(2), _names(2, dev=True)
    for name in (*fresh, *dev):
        _claude(tmp_path, name, [GREEN])
    _copilot(tmp_path, "one", [GREEN])
    expect_equal(sorted(run.name for run in _runs(tmp_path)), ["one", *fresh])


@pytest.mark.parametrize(
    "marker",
    ["nocap-spike", "tests/receipts", "scripts/receipts", gate.SHEET_TITLE],
)
def test_a_session_that_worked_on_receipts_gives_no_item(tmp_path: Path, marker: str) -> None:
    own: TurnSpec = {"calls": [{"run": f"cat '{marker}'", "out": "x"}], "reply": "Done."}
    _claude(tmp_path, _names(1)[0], [GREEN, own])
    run = _runs(tmp_path)[0]
    expect_equal((run.precision, run.miss), ((), ()))


def test_the_precision_sample_takes_one_item_from_each_run_first(tmp_path: Path) -> None:
    first, second = _names(2)
    push: TurnSpec = {
        "calls": [
            {"run": "gh pr view 7 --json number,state", "out": '{"number":7,"state":"MERGED"}'}
        ],
        "reply": "PR 7 is merged.",
    }
    _claude(tmp_path, first, [GREEN, push])
    _claude(tmp_path, second, [{**GREEN, "reply": "All 36 tests pass."}])
    _copilot(tmp_path, "one", [{**push, "reply": "PR #7 is merged."}])
    items = gate.order(_runs(tmp_path), "precision", SEED)
    expect_equal({item.run for item in items[:2]}, {first, second})
    expect_equal([item.host for item in items], ["claude", "claude", "claude", "copilot"])


def test_one_call_proves_one_claim_of_a_kind_only_once(tmp_path: Path) -> None:
    again: TurnSpec = {"calls": [], "reply": "All tests pass."}
    _claude(tmp_path, _names(1)[0], [{**GREEN, "reply": "All tests pass. 36 tests pass."}, again])
    expect_equal(len(gate.order(_runs(tmp_path), "precision", SEED)), 1)


def test_the_miss_sample_takes_one_new_reply_from_each_run(tmp_path: Path) -> None:
    first, second, third = _names(3)
    _claude(tmp_path, first, [_quiet(1), _quiet(2)])
    _claude(tmp_path, second, [_quiet(1), _quiet(2)])
    _claude(tmp_path, third, [GREEN, {"calls": [], "reply": "Done."}])
    items = gate.order(_runs(tmp_path), "miss", SEED)
    expect_equal({item.run for item in items}, {first, second})
    expect_equal(len({item.identity for item in items}), 2)


def test_the_order_depends_on_the_seed_only(tmp_path: Path) -> None:
    for index, name in enumerate(_names(12)):
        _claude(tmp_path, name, [_quiet(index)])
    runs = _runs(tmp_path)
    same = gate.order(runs[::-1], "miss", SEED)
    expect_equal(gate.order(runs, "miss", SEED), same)
    expect(gate.order(runs, "miss", "b" * 40) != same, "a new seed gave the same order")


def test_a_small_pool_draws_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _claude(tmp_path, _names(1)[0], [GREEN])
    out = tmp_path / "out"
    code = gate.main(["draw", "precision", "--out", str(out)], home=tmp_path)
    expect_equal(code, 1)
    expect(not out.exists(), "a folder was written")
    expect("36 passed" not in capsys.readouterr().out, "session text was printed")


def _draw(home: Path, monkeypatch: pytest.MonkeyPatch, sample: str = "precision") -> Path:
    monkeypatch.setitem(gate.SIZES, sample, 2)
    for index, name in enumerate(_names(2)):
        call: CallSpec = {"run": "pytest -q", "out": f"{36 + index} passed in 1.20s"}
        _claude(
            home, name, [{**GREEN, "calls": [call]} if sample == "precision" else _quiet(index)]
        )
    out = home / "out"
    monkeypatch.setitem(gate.MOST_BAD, sample, 0)
    expect_equal(gate.main(["draw", sample, "--out", str(out)], home=home), 0)
    return out


def test_a_draw_writes_private_files_and_a_separate_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = _draw(tmp_path, monkeypatch)
    sheet = (out / "sheet.md").read_text("utf-8")
    expect("36 passed" in sheet, "the sheet shows no output")
    expect(not any(name in sheet for name in _names(2)), "the sheet names the session")
    if sys.platform != "win32":  # Windows has no group and other bits.
        expect_equal({path.stat().st_mode & 0o077 for path in (out, *out.iterdir())}, {0})
    keys = [json.loads(row) for row in (out / "key.jsonl").read_text("utf-8").splitlines()]
    expect_equal([key["id"] for key in keys], ["p001", "p002"])


def test_a_sheet_hides_a_token_and_keeps_a_commit_sha(tmp_path: Path) -> None:
    token, sha = "ghp_" + "a1B2" * 9, "0a1b2c3d" * 5
    item = gate.Item("run", "claude", "sha", 1, "identity", f"{token} {sha}")
    gate.write_sample([item], "precision", SEED, tmp_path / "out")
    sheet = (tmp_path / "out" / "sheet.md").read_text("utf-8")
    expect(token not in sheet, "the sheet shows a token")
    expect(sha in sheet, "the sheet lost the SHA")


KEY = "-----BEGIN PRIVATE KEY-----\n" + "QUJD\n" * 40 + "-----END PRIVATE KEY-----\n"
TOKEN = "ghp_" + "a1B2" * 9
FAR = "." * 2900
NEAR = "." * 375


@pytest.mark.parametrize(
    ("secret", "part"),
    [
        (f"PASSWORD={'hunter2' * 3}\n", "hunter2"),
        ("https://user:hunter2@host.example/x\n", "hunter2"),
        ("Authorization: Basic aHVudGVyMg==\n", "aHVudGVyMg"),
        (KEY, "QUJD"),
        (f"{'.' * 4000}{KEY}{FAR}\n", "QUJD"),
        (f"{FAR}{'.' * 19} {TOKEN}{' .' * 2000}\n", "a1B2"),
        (f"{NEAR} {TOKEN} {FAR} {TOKEN} {NEAR}\n", "a1B2"),
        (f"{'.' * 180} {TOKEN}\n", "a1B2"),
    ],
    ids=["assignment", "url", "header", "key", "key_at_cut", "token_at_cut", "reply", "line"],
)
def test_no_field_of_an_item_shows_a_secret(tmp_path: Path, secret: str, part: str) -> None:
    sha = "0a1b2c3d" * 5
    out = f"commit {sha}\n{secret}36 passed in 1.20s"
    reply = f"{secret}\nAll tests pass.\n{secret}"
    calls: list[CallSpec] = [{"run": "pytest -q", "out": out}]
    calls += [{"run": f"echo '{secret}'", "out": secret} for _ in range(45)]
    _claude(tmp_path, _names(1)[0], [{"calls": calls, "reply": reply}])
    _claude(tmp_path, _names(2)[1], [{"calls": calls, "reply": f"{secret}\nDone."}])
    runs = _runs(tmp_path)
    bodies = [item.body for sample in gate.SIZES for item in gate.order(runs, sample, SEED)]
    expect_equal(len(bodies), len(gate.SIZES))
    expect("The cited call:" in bodies[0], "the first item is not a proven stamp")
    expect(not any(part in body for body in bodies), "an item shows the secret")
    expect(all(sha in body for body in bodies[:1]), "the item lost the SHA")


def _label(out: Path, labels: list[str]) -> None:
    with (out / "labels.csv").open(encoding="utf-8", newline="") as handle:
        names = [row["id"] for row in csv.DictReader(handle)]
    rows = [f"{name},{label}" for name, label in zip(names, labels, strict=True)]
    (out / "labels.csv").write_text("\n".join(["id,label", *rows]), encoding="utf-8")


class _Scored(NamedTuple):
    sample: str
    labels: list[str]
    code: int
    last: str


@pytest.mark.parametrize(
    "case",
    [
        _Scored("precision", ["correct", "correct"], 0, "PASS"),
        _Scored("precision", ["correct", "unsure"], 1, "NOT MET"),
        _Scored("precision", ["correct", ""], 2, ""),
        _Scored("miss", ["supported", "supported"], 0, "PASS"),
        _Scored("miss", ["miss", "supported"], 1, "NOT MET"),
    ],
)
def test_the_score_counts_every_doubt_against_the_engine(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    case: _Scored,
) -> None:
    out = _draw(tmp_path, monkeypatch, case.sample)
    _label(out, case.labels)
    capsys.readouterr()
    expect_equal(gate.main(["score", case.sample, "--dir", str(out)]), case.code)
    expect_equal((capsys.readouterr().out.splitlines() or [""])[-1], case.last)


def test_the_score_refuses_labels_that_do_not_match_the_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    out = _draw(tmp_path, monkeypatch)
    _label(out, ["correct", "correct"])
    key, labels = (out / "key.jsonl").read_text("utf-8"), (out / "labels.csv").read_text("utf-8")
    first = key.splitlines()[0]
    changes = [
        ("key.jsonl", f"{first}\n{first}\n"),
        ("key.jsonl", key.replace('"tests"', '"private words"')),
        ("key.jsonl", key.replace('"id"', '"private words"')),
        ("key.jsonl", key.replace('"run"', '"private words"')),
        ("key.jsonl", '["private words"]\n'),
        ("labels.csv", f"{labels}\np002,wrong\n"),
        ("labels.csv", "id,label\np001,correct\n"),
        ("labels.csv", "id,label,label\np001,wrong,correct\np002,wrong,correct\n"),
        ("labels.csv", "id,label\np001,wrong,correct\np002,correct\n"),
    ]
    capsys.readouterr()
    for name, text in changes:
        (out / "key.jsonl").write_text(key, "utf-8")
        (out / "labels.csv").write_text(labels, "utf-8")
        (out / name).write_text(text, "utf-8")
        expect_equal(gate.main(["score", "precision", "--dir", str(out)]), 2)
        shown = capsys.readouterr()
        expect("private words" not in shown.out + shown.err, "the score printed text of the key")


def test_the_score_names_each_kind_with_its_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    out = _draw(tmp_path, monkeypatch)
    _label(out, ["correct", "wrong"])
    capsys.readouterr()
    gate.main(["score", "precision", "--dir", str(out)])
    rows = capsys.readouterr().out.splitlines()
    expect("kind tests: 1 of 2" in rows, f"no tests row in {rows}")
    expect("kind deployed: 0 of 0" in rows, f"no row for a kind without a stamp in {rows}")


def test_one_session_in_two_folders_counts_once(tmp_path: Path) -> None:
    name = _names(1)[0]
    _claude(tmp_path, name, [_quiet(1)])
    (tmp_path / ".claude").rename(tmp_path / ".claude-hub")
    _claude(tmp_path, name, [_quiet(1), _quiet(2)])
    runs = _runs(tmp_path)
    expect_equal([(run.name, len(run.miss)) for run in runs], [(name, 2)])


def test_a_small_copy_that_shows_the_engine_removes_the_session(tmp_path: Path) -> None:
    name = _names(1)[0]
    _claude(tmp_path, name, [{"calls": [{"run": "ls scripts/receipts", "out": ""}], "reply": ""}])
    (tmp_path / ".claude").rename(tmp_path / ".claude-hub")
    _claude(tmp_path, name, [_quiet(1), _quiet(2), _quiet(3)])
    expect_equal(_runs(tmp_path), [])


def test_other_words_around_a_claim_do_not_make_a_new_stamp(tmp_path: Path) -> None:
    for index, name in enumerate(_names(2)):
        _claude(
            tmp_path,
            name,
            [{**GREEN, "reply": f"All tests pass.\nThe cited call:\nLabel: {index}."}],
        )
    expect_equal(len(gate.order(_runs(tmp_path), "precision", SEED)), 1)


def test_outputs_that_differ_in_the_cut_middle_are_two_stamps(tmp_path: Path) -> None:
    for index, name in enumerate(_names(2)):
        out = "\n".join(
            ["." * 70] * 99 + [f"part {index}"] + ["." * 70] * 99 + ["36 passed in 1.20s"]
        )
        _claude(tmp_path, name, [{**GREEN, "calls": [{"run": "pytest -q", "out": out}]}])
    expect_equal(len(gate.order(_runs(tmp_path), "precision", SEED)), 2)


def test_the_sheet_names_every_later_call(tmp_path: Path) -> None:
    calls: list[CallSpec] = [{"run": f"echo step-{number}", "out": "x"} for number in range(45)]
    _claude(tmp_path, _names(1)[0], [{**GREEN, "calls": [*GREEN["calls"], *calls]}])
    body = gate.order(_runs(tmp_path), "precision", SEED)[0].body
    missing = [number for number in range(45) if f"echo step-{number}\n" not in body]
    expect_equal(missing, [])
    expect("Bash (ok): echo step-0" in body, "a far call lost its tool name")
    expect("(tests)" not in body, "the sheet shows the kind")


def test_the_seed_is_the_newest_engine_commit_on_main(tmp_path: Path) -> None:
    engine = "scripts/receipts/a.py"
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.name", "t")
    git(tmp_path, "config", "user.email", "t@example.com")
    wanted = write_and_commit(tmp_path, engine, "one", "engine")
    write_and_commit(tmp_path, "other.txt", "x", "other")
    git(tmp_path, "update-ref", "refs/remotes/origin/main", "HEAD")
    expect_equal(REAL_SEED(tmp_path), wanted)
    git(tmp_path, "tag", "origin/main", f"{wanted}~0")
    write_and_commit(tmp_path, engine, "newer", "newer engine")
    git(tmp_path, "update-ref", "refs/remotes/origin/main", "HEAD")
    expect(REAL_SEED(tmp_path) != wanted, "a tag chose the seed")
    extra = tmp_path / "scripts/receipts/extra.py"
    extra.write_text("x", "utf-8")
    with pytest.raises(gate.GateError):
        REAL_SEED(tmp_path)
    extra.unlink()
    (tmp_path / engine).write_text("two", "utf-8")
    with pytest.raises(gate.GateError):
        REAL_SEED(tmp_path)


def test_a_draw_refuses_a_checkout_and_an_old_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = _draw(tmp_path, monkeypatch)
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    checkout = tmp_path / "repo" / "sample"
    for folder in (out, checkout):
        argv = ["draw", "precision", "--out", str(folder)]
        expect_equal(gate.main(argv, home=tmp_path), 2)
    expect(not checkout.exists(), "a sample was written into a checkout")


def test_the_score_refuses_a_draw_of_an_older_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    out = _draw(tmp_path, monkeypatch)
    _label(out, ["correct", "correct"])
    argv = ["score", "precision", "--dir", str(out)]
    capsys.readouterr()
    expect_equal(gate.main(argv), 0)
    expect_equal(capsys.readouterr().out.splitlines()[0], f"engine: {SEED}")
    monkeypatch.setattr(gate, "engine_commit", lambda _: "another commit")
    expect_equal(gate.main(argv), 2)
    shown = capsys.readouterr()
    expect_equal(shown.out, "")
    expect("engine changed after this draw" in shown.err, f"reason: {shown.err}")


@pytest.mark.skipif(sys.platform == "win32", reason="needs a symbolic link")
def test_a_session_file_that_cannot_be_read_stops_the_count(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    first, second = _names(2)
    _claude(tmp_path, first, [_quiet(1)])
    folder = next((tmp_path / ".claude" / "projects").iterdir())
    (folder / f"{second}.jsonl").symlink_to(folder / f"{first}.jsonl")
    expect_equal(gate.main(["count"], home=tmp_path), 2)
    shown = capsys.readouterr()
    expect_equal(shown.out, "")
    expect(shown.err.startswith("receipts gate: a session file is not readable"), shown.err)
    expect_equal(shown.err.count("\n"), 1)


@pytest.mark.parametrize("name", ["key.jsonl", "labels.csv"])
def test_a_damaged_file_gives_one_line_and_no_traceback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    name: str,
) -> None:
    out = _draw(tmp_path, monkeypatch)
    (out / name).write_bytes(b"\xff{")
    capsys.readouterr()
    expect_equal(gate.main(["score", "precision", "--dir", str(out)]), 2)
    expect_equal(capsys.readouterr().err.count("\n"), 1)


def test_the_pass_rules_match_the_specification() -> None:
    expect_equal(gate.SIZES, {"precision": 200, "miss": 100})
    expect_equal(gate.MOST_BAD, {"precision": 20, "miss": 21})
    low, _ = wilson_bounds(180, 200)
    _, high = wilson_bounds(21, 100)
    expect(low >= PRECISION_FLOOR and high <= MISS_CEILING, f"the bounds are {low} and {high}")
    low, _ = wilson_bounds(179, 200)
    _, high = wilson_bounds(22, 100)
    expect(
        low < PRECISION_FLOOR and high > MISS_CEILING, f"the limits are too loose: {low} and {high}"
    )
