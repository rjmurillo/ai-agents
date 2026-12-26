"""The Forge stores immutable versions and answers by date (issue #8535)."""

from __future__ import annotations

import errno
import json
import os
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from scripts.forge.schema import ForgeError, NotGradeableError, Window
from scripts.forge.store import Forge, digest_of
from tests.forge.forge_helpers import NEXT, REVIEW, SHIP, WEEK, Work, profile
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from scripts.forge.schema import Profile

LONGER = Work(output=140)


def test_a_later_build_adds_a_version_and_leaves_the_old_bytes(tmp_path: Path) -> None:
    store = Forge(tmp_path)
    [old] = store.add([profile()])
    before = old.read_bytes()

    [new] = store.add([profile(window=NEXT, work=LONGER)])

    expect_equal(old.read_bytes(), before)
    expect_equal(store.versions(REVIEW), [WEEK.version, NEXT.version])
    expect(new != old, "the new version replaced the old one")


def test_versions_order_by_window_end(tmp_path: Path) -> None:
    # The later version starts first, so an order by start date gives the old one.
    long = Window("2026-11-20", "2026-12-15")
    store = Forge(tmp_path)
    store.add([profile()])
    store.add([profile(window=long)])
    expect_equal(store.versions(REVIEW), [WEEK.version, long.version])
    expect_equal(store.baseline(REVIEW, "2026-12-15")["version"], long.version)


def test_a_stored_file_does_not_grow_a_line_per_session(tmp_path: Path) -> None:
    [path] = Forge(tmp_path).add([profile()])
    text = path.read_text(encoding="utf-8")
    expect_equal(len(profile()["sources"]["transcripts"]["session_refs"]), 60)
    expect_equal(sum("sha256:" in line for line in text.splitlines()), 2)
    expect_equal(json.loads(text), profile())


def test_the_same_build_twice_writes_nothing(tmp_path: Path) -> None:
    store = Forge(tmp_path)
    store.add([profile()])
    expect_equal(store.add([profile()]), [])


@pytest.mark.parametrize(
    "late",
    [
        profile(work=LONGER),
        profile(window=Window("2026-11-20", "2026-12-07")),
        profile(window=Window("2026-12-02", "2026-12-08")),
    ],
    ids=["rewrite", "older", "same-end"],
)
def test_a_build_that_could_change_a_past_answer_is_refused_whole(
    tmp_path: Path, late: Profile
) -> None:
    store = Forge(tmp_path)
    store.add([profile()])
    with pytest.raises(ForgeError):
        store.add([profile(SHIP), late])
    # The accepted half of the batch is not written either.
    expect_equal(store.subjects(), [REVIEW])


def test_an_interrupted_write_leaves_no_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    full = OSError("disk full")

    def fail(*_args: Path) -> None:
        raise full

    store = Forge(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(os, "link", fail)
        with pytest.raises(OSError, match="disk full"):
            store.add([profile()])
    expect_equal(store.versions(REVIEW), [])
    expect_equal(len(store.add([profile()])), 1)


def test_two_builds_at_the_same_time_keep_one_whole_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    link = os.link
    winner = profile(work=LONGER)

    def link_after_the_other_build(part: Path, path: Path) -> None:
        with monkeypatch.context() as other:
            other.setattr(os, "link", link)
            other.setattr(os, "getpid", lambda: 1)
            Forge(tmp_path).add([winner])
        link(part, path)

    monkeypatch.setattr(os, "link", link_after_the_other_build)
    with pytest.raises(FileExistsError):
        Forge(tmp_path).add([profile()])
    expect_equal(Forge(tmp_path).baseline(REVIEW, WEEK.end), winner)
    expect_equal([path.name for path in tmp_path.rglob("*.part")], [])


def test_a_version_another_build_stored_first_is_not_called_stored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    link = os.link

    def link_then_the_other_build(part: Path, path: Path) -> None:
        link(part, path)
        monkeypatch.setattr(os, "link", link)
        Forge(tmp_path).add([profile(SHIP, work=LONGER)])

    monkeypatch.setattr(os, "link", link_then_the_other_build)
    with pytest.raises(ForgeError, match="exists with other content"):
        Forge(tmp_path).add([profile(), profile(SHIP)])


def test_an_edited_version_is_refused(tmp_path: Path) -> None:
    store = Forge(tmp_path)
    [path] = store.add([profile()])
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('"sessions": 60', '"sessions": 61'), encoding="utf-8")
    with pytest.raises(ForgeError, match="changed after"):
        store.load(REVIEW, WEEK.version)


def test_a_version_of_another_schema_is_named_as_such(tmp_path: Path) -> None:
    store = Forge(tmp_path)
    old = profile()
    old["schema_version"] = 0
    old["digest"] = digest_of(old)
    store.add([old])
    with pytest.raises(ForgeError, match="has schema 0, not 1"):
        store.load(REVIEW, WEEK.version)


def test_a_version_without_a_field_is_refused(tmp_path: Path) -> None:
    store = Forge(tmp_path)
    [path] = store.add([profile()])
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["gradeable"]
    path.write_text(json.dumps(data | {"digest": digest_of(data)}), encoding="utf-8")
    with pytest.raises(ForgeError, match="changed after"):
        store.load(REVIEW, WEEK.version)


@pytest.mark.parametrize("started", [True, False])
def test_a_full_disk_leaves_no_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, started: bool
) -> None:
    def fail(path: Path, *_args: str, **_kwargs: str) -> None:
        if started:
            path.touch()
        raise OSError(errno.ENOSPC, "disk full")

    monkeypatch.setattr(Path, "write_text", fail)
    with pytest.raises(OSError, match="disk full"):
        Forge(tmp_path).add([profile()])
    expect_equal([path for path in tmp_path.rglob("*") if path.is_file()], [])


def test_a_version_filed_under_another_name_is_refused(tmp_path: Path) -> None:
    store = Forge(tmp_path)
    [path] = store.add([profile()])
    path.parent.rename(path.parent.with_name("ship"))
    with pytest.raises(ForgeError, match="changed after"):
        store.load(SHIP, WEEK.version)


def test_an_unreadable_version_is_refused(tmp_path: Path) -> None:
    store = Forge(tmp_path)
    [path] = store.add([profile()])
    for text in ("{", "[]", "{}"):
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ForgeError, match="unreadable"):
            store.load(REVIEW, WEEK.version)


@pytest.mark.parametrize(
    ("at", "version", "settled"),
    [
        ("2026-12-08", WEEK.version, True),
        ("2026-12-14", WEEK.version, True),
        ("2026-12-15", NEXT.version, True),
        ("2026-12-16", NEXT.version, False),
    ],
)
def test_the_baseline_at_a_date_never_reads_later_behavior(
    tmp_path: Path, at: str, version: str, *, settled: bool
) -> None:
    store = Forge(tmp_path)
    store.add([profile()])
    store.add([profile(window=NEXT)])
    expect_equal(store.baseline(REVIEW, at)["version"], version)
    expect_equal(store.is_settled(REVIEW, at), settled)


def test_a_settled_answer_survives_a_later_build(tmp_path: Path) -> None:
    store = Forge(tmp_path)
    store.add([profile()])
    settled, open_date = "2026-12-08", "2026-12-20"
    expect(store.is_settled(REVIEW, settled), "the newest end is settled")
    expect(not store.is_settled(REVIEW, open_date), "a date past the newest end is open")
    store.add([profile(window=NEXT)])
    answers = [store.baseline(REVIEW, at)["version"] for at in (settled, open_date)]
    expect_equal(answers, [WEEK.version, NEXT.version])


def test_a_date_before_the_first_version_has_no_baseline(tmp_path: Path) -> None:
    store = Forge(tmp_path)
    store.add([profile()])
    with pytest.raises(ForgeError, match="no baseline"):
        store.baseline(REVIEW, "2026-12-07")
    with pytest.raises(ForgeError, match="not a YYYY-MM-DD"):
        store.baseline(REVIEW, "yesterday")


def test_a_thin_baseline_is_refused_unless_the_caller_accepts_it(tmp_path: Path) -> None:
    store = Forge(tmp_path)
    store.add([profile(sessions=59)])
    with pytest.raises(NotGradeableError, match="sessions"):
        store.baseline(REVIEW, "2026-12-08")
    kept = store.baseline(REVIEW, "2026-12-08", require_gradeable=False)
    expect(not kept["gradeable"], "a thin profile is marked gradeable")


def test_the_digest_covers_every_field() -> None:
    one = profile()
    for name in one.keys() - {"digest"}:
        changed = cast("Profile", {**one, name: "changed"})
        expect(digest_of(changed) != one["digest"], f"{name} is outside the digest")
