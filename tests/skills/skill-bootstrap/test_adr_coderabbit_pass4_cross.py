"""Tests for the CodeRabbit pass 4 items that crossed module groups: A2, B17 and C11."""

from __future__ import annotations

import os
import time
import tracemalloc
from pathlib import Path
from typing import TYPE_CHECKING, Any

import adr_commits
import adr_locate
import adr_log
import adr_reason
import adr_shape
import adr_write
import pytest

from tests.step_mutants import mutant_of

if TYPE_CHECKING:
    from collections.abc import Callable

F3 = "`" * 3
ORIGIN = "https://github.com/o/r"
WHY = "Because the team already runs it in production and a second system needs a second on-call."


def _cut_fence_body() -> str:
    """An example fence holding a breaking line that closes only past the 64 KiB body cap."""
    filler = "x" * (adr_commits.MAX_BODY_CHARS + 100)
    return f"{WHY}\n\n{F3}\nexample\n\nBREAKING CHANGE: demo only\n{filler}\n{F3}"


def test_a_commit_fence_cut_by_the_cap_does_not_make_it_breaking() -> None:
    raw = (
        b"tree " + b"0" * 40 + b"\nauthor a <a@b> 1700000000 +0000\n\n"
        b"feat: adopt the new parser\n\n" + _cut_fence_body().encode()
    )

    record = adr_commits.parse_commit_object("1" * 40, raw)

    assert len(record.body) == adr_commits.MAX_BODY_CHARS and not record.breaking


def test_a_real_breaking_footer_is_still_read_from_the_whole_message() -> None:
    raw = (
        b"tree " + b"0" * 40 + b"\nauthor a <a@b> 1700000000 +0000\n\n"
        b"feat: adopt the new parser\n\nBody.\n\nBREAKING CHANGE: the old parser is gone."
    )

    assert adr_commits.parse_commit_object("1" * 40, raw).breaking


def test_a_pr_fence_cut_by_the_cap_does_not_make_it_breaking() -> None:
    row = {
        "number": 5,
        "title": "feat: adopt the new parser",
        "body": _cut_fence_body(),
        "url": f"{ORIGIN}/pull/5",
        "merged_at": "2026-03-04T10:00:00Z",
        "author": {"login": "ada"},
    }

    (kept,) = adr_commits.select_prs([row], {}, ORIGIN)

    assert not kept.breaking and len(kept.body) == adr_commits.MAX_BODY_CHARS


@pytest.mark.parametrize(
    ("value", "kept"),
    [
        ("docs/My  Decisions.md", "docs/My  Decisions.md"),
        ("docs/a\nb.md", "docs/a b.md"),
        ("docs/a b.md", "docs/a b.md"),
    ],
)
def test_a_log_file_name_keeps_its_exact_spacing_on_one_line(value: str, kept: str) -> None:
    assert adr_locate.clean_source({"file": value})["file"] == kept


@pytest.mark.parametrize(
    ("subject", "bump"),
    [
        ("feat(runtime)!: Upgrade Python to 3.14", False),
        ("feat!: bump lodash to 4.17.21", False),
        ("feat(runtime): Upgrade Python to 3.14", True),
        ("chore(deps): bump lodash from 4.17.20 to 4.17.21", True),
    ],
)
def test_a_breaking_marker_keeps_a_bump_title_out_of_housekeeping(subject: str, bump: bool) -> None:
    assert adr_shape.is_release_or_bump_subject(subject) is bump
    if not bump:
        assert adr_shape.is_decision_commit(subject)


def test_an_api_address_in_html_url_is_incomplete_without_an_origin() -> None:
    row = {
        "number": 3,
        "title": "Adopt Rust for the parser",
        "body": WHY,
        "html_url": "https://api.github.com/repos/o/r/pulls/3",
        "merged_at": "2026-03-04T10:00:00Z",
        "author": {"login": "ada"},
    }
    dropped: dict[str, int] = {}

    assert adr_commits.select_prs([row], dropped) == [] and dropped["pr_incomplete"] == 1


# Clock kept: a compiled pattern called on one hostile line. No count sees it: the test runs the
# pattern directly, so the meter counts 0 steps, and the cost is inside one regex call. Shipped it
# takes 0.0 s of CPU. With the separator changed to take `&` with no blank before it, the match
# ran past 4 s, where a 4 s alarm stopped it (2026-12-06). A loaded runner can fail this with
# correct code.
def test_an_ampersand_joined_url_list_before_prose_is_rejected_quickly() -> None:
    value = "https://a/b&" * 22 + " prose here"

    start = time.process_time()
    matched = adr_shape._REFERENCES_ONLY.search(value)

    assert matched is None and time.process_time() - start < 0.5


@pytest.mark.parametrize("value", ["#1, #2 and #3.", "12 & 13", "ABC-12; 13", "https://x?a=1&b=2"])
def test_reference_lists_still_count_as_references(value: str) -> None:
    assert adr_shape._REFERENCES_ONLY.search(value)


def test_no_reader_sees_a_partial_file_before_it_is_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "docs" / "0002-x.md"
    data = b"# 2. X\n" * 1000
    real_link = os.link
    seen: list[tuple[bool, bytes]] = []

    def watching(source: str, name: Path) -> None:
        seen.append((Path(name).exists(), Path(source).read_bytes()))
        real_link(source, name)

    monkeypatch.setattr(os, "link", watching)
    adr_write.create_new(target, data)

    assert seen == [(False, data)] and target.read_bytes() == data
    assert [p.name for p in target.parent.iterdir()] == ["0002-x.md"]


def test_without_hard_links_the_file_is_written_in_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "0002-x.md"

    def no_links(source: str, name: Path) -> None:
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(os, "link", no_links)
    adr_write.create_new(target, b"body")

    assert target.read_bytes() == b"body" and [p.name for p in tmp_path.iterdir()] == ["0002-x.md"]


def test_a_failed_publish_leaves_neither_the_target_nor_a_temporary_file(tmp_path: Path) -> None:
    target = tmp_path / "0002-x.md"
    data: Any = "not bytes"

    with pytest.raises(TypeError):
        adr_write.create_new(target, data)

    assert list(tmp_path.iterdir()) == []


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes")
def test_a_published_file_has_the_mode_open_would_give(tmp_path: Path) -> None:
    target = tmp_path / "0002-x.md"
    umask = os.umask(0)
    os.umask(umask)

    adr_write.create_new(target, b"body")

    assert target.stat().st_mode & 0o777 == 0o666 & ~umask


@pytest.mark.parametrize(
    "line",
    [
        "fixes https://example.com/path,a",
        "fixes https://a/b,https://c/d",
        "fixes https://x/y,o/r#4",
        "fixes https://a/b?x=1&y=2, https://c/d",
    ],
)
def test_a_url_keeps_a_comma_that_starts_no_other_reference(line: str) -> None:
    assert adr_shape.FIXES_ONLY.match(line)


# Clock kept: a compiled pattern called on one hostile line. No count sees it: the test runs the
# pattern directly, so the meter counts 0 steps, and the cost is inside one regex call. Shipped it
# takes 0.0 s of CPU on each input. With the URL class changed to `\S+`, so that a URL keeps every
# comma, the `https://x,AB-1,` input ran past 4 s, where a 4 s alarm stopped it (2026-12-06). A
# loaded runner can fail this with correct code.
@pytest.mark.parametrize(
    "value",
    [
        "https://x,1,1," * 14 + " prose",
        "https://x,AB-1," * 14 + " prose",
        "https://x,a," * 16 + " prose",
    ],
)
def test_url_commas_never_make_the_reference_list_backtrack(value: str) -> None:
    start = time.process_time()
    matched = adr_shape._REFERENCES_ONLY.search(value)

    assert matched is None and time.process_time() - start < 0.5


def test_a_peer_section_after_a_ledger_is_not_the_last_records_reason() -> None:
    log = (
        "# Decision log\n\n- D-1: Adopt trunk-based development for every repo\n"
        "- D-2: Use Renovate for dependency updates\n\n## How to add a decision\n\n"
        "Add one line per decision because reviewers read this file first.\n"
    )

    entries = adr_log.split_decision_log(log)

    assert [entry.id for entry in entries] == ["D-1", "D-2", None]
    assert "reviewers read" not in entries[1].text


def test_a_subsection_under_a_heading_decision_stays_with_it() -> None:
    log = "# Log\n\n## D-3 - Keep Postgres\n\n### Rationale\n\nBecause the team knows it.\n"

    (entry,) = [e for e in adr_log.split_decision_log(log) if e.id]

    assert entry.id == "D-3" and "team knows it" in entry.text


def test_a_github_merge_time_with_z_is_read_on_every_python() -> None:
    assert adr_commits._merged_day("2026-01-01T00:00:00Z") == "2026-01-01"


# The footer pattern ends an issue list at 999 items, so a long list does not grow the regex stack
# with the line. A clock cannot see that: with the repeat unbounded, the 1.2 million character
# body took 0.17 to 0.22 s of CPU against 0.004 s as shipped (2026-12-06), under any bound that a
# loaded runner allows. Peak memory sees it, and a loaded runner cannot change it: 2.4 MB as
# shipped (2 bytes a character), 98 MB with the repeat unbounded (82 bytes a character).
_FOOTER_BYTES_PER_CHAR = 10
_FOOTER_BODY = "Body.\n\nBREAKING CHANGE: x\n\na " + "#b " * 400_000 + "!"


def _peak_bytes(run: Callable[[], None]) -> int:
    """Measure the most memory that ``run()`` holds at one time.

    Under ``-X tracemalloc`` the reset clears the outer trace's peak. Tracing stays on.

    Returns:
        The peak, in bytes, of memory that Python allocated while ``run()`` ran.
    """
    started_here = not tracemalloc.is_tracing()
    try:
        if started_here:
            tracemalloc.start()
        tracemalloc.reset_peak()
        base = tracemalloc.get_traced_memory()[0]
        run()
        peak = tracemalloc.get_traced_memory()[1] - base
    finally:
        if started_here and tracemalloc.is_tracing():
            tracemalloc.stop()
    return peak


def _assert_flat_memory(breaking_change: Callable[[str, str], bool]) -> None:
    if breaking_change("feat: x", _FOOTER_BODY):
        pytest.fail("the footer line is not a breaking change, so this check measures another path")

    def run() -> None:
        breaking_change("feat: x", _FOOTER_BODY)

    peak = _peak_bytes(run)
    limit = _FOOTER_BYTES_PER_CHAR * len(_FOOTER_BODY)
    assert peak <= limit, f"peak memory {peak} bytes for {len(_FOOTER_BODY)} characters"


def test_a_long_issue_list_footer_line_costs_flat_memory() -> None:
    _assert_flat_memory(adr_reason.breaking_change)


def test_the_footer_memory_bound_fails_with_the_issue_list_unbounded() -> None:
    """Negative control: the same check on the shipped module with the 999 item cap removed.

    The mutant gives the same answer as the shipped function, so the check only sees its cost.
    """
    unbounded = mutant_of(
        adr_reason,
        "breaking_change",
        r"(?:,?[ \t]+#[^\s#,]+){0,999}",
        r"(?:,?[ \t]+#[^\s#,]+)*",
    )

    with pytest.raises(AssertionError, match="peak memory"):
        _assert_flat_memory(unbounded)


# Round 14 review findings


# Clock kept: a compiled pattern called on one hostile line. No count sees it: the test runs the
# pattern directly, so the meter counts 0 steps, and the cost is inside one regex call. Shipped it
# takes 0.0 s of CPU. With the URL class changed to `\S+`, so that a URL keeps every comma, the
# match ran past 4 s, where a 4 s alarm stopped it (2026-12-06). A loaded runner can fail this
# with correct code.
def test_a_comma_before_and_never_makes_fixes_only_backtrack() -> None:
    line = "fixes " + "https://x,and " * 200 + "prose"

    start = time.process_time()
    matched = adr_shape.FIXES_ONLY.match(line)

    assert matched is None and time.process_time() - start < 0.5
    assert adr_shape.FIXES_ONLY.match("fixes https://x/a,and https://y/b")


def test_a_heading_decision_keeps_its_subsection_after_a_peer_section() -> None:
    log = (
        "# Log\n\n## Overview\n\nText.\n\n## D-3 - Keep Postgres\n\n"
        "### Rationale\n\nBecause the team knows it.\n"
    )

    (entry,) = [e for e in adr_log.split_decision_log(log) if e.id]

    assert entry.id == "D-3" and "team knows it" in entry.text


def test_a_long_issue_list_footer_still_reaches_the_breaking_line() -> None:
    refs = " ".join(f"#{n}" for n in range(101))

    assert adr_reason.breaking_change(
        "feat: x", f"Body.\n\nCloses {refs}\nBREAKING CHANGE: drop v1\n"
    )
