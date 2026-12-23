"""Tests for input caps and linear-time patterns in the ADR backfill modules.

Each timing case calls the function directly, so a cap applied earlier in the pipeline cannot
hide a slow pattern. Every case uses 200,000 characters and must finish in under one second.
"""

from __future__ import annotations

import importlib.util
import json
import time
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import adr_commits
import adr_docs
import adr_locate
import adr_log
import adr_scan
import adr_shape
import bootstrap_adr
import pytest
from adr_helpers import commit, new_repo, write

from tests.step_meter import steps_in
from tests.step_mutants import mutant_of

N = 200_000
LIMIT_S = 1.0


def _cpu_seconds(call: Callable[[], object]) -> float:
    start = time.process_time()
    call()
    return time.process_time() - start


@pytest.mark.parametrize(
    ("name", "call"),
    [
        ("_H1", lambda: adr_locate._H1.fullmatch("# a" + " " * N + "b")),
        ("_H2", lambda: adr_locate._H2.fullmatch("## a" + " " * N + "b")),
        ("_H2 marks", lambda: adr_locate._H2.fullmatch("## a" + "# " * (N // 2) + "b")),
        ("is_decision_commit", lambda: adr_shape.is_decision_commit("Adopt x" + " " * N + "y")),
        ("pr reference marks", lambda: adr_shape.is_decision_commit("Adopt x" + "(#1" * (N // 3))),
        ("urls_in", lambda: adr_commits.urls_in("https://a" + "." * N + "b")),
        ("replace", lambda: adr_shape.is_decision_shaped_title("replace " * (N // 5))),
        ("adr_title", lambda: adr_locate.adr_title("commit", "x" + " " * N + "y")),
        ("title with prefix", lambda: adr_locate.adr_title("pr", "feat: a" + " " * N + "(#1")),
        (
            "file action line",
            lambda: adr_shape.has_stated_rationale("Adopt x for all", "added " + "." * N + " x"),
        ),
        ("entry_date", lambda: adr_log.entry_date("a" + " " * N + "y")),
        ("log heading", lambda: adr_log.split_decision_log("## D1 " + " " * N + "x")),
    ],
)
def test_a_hostile_200k_string_is_linear(name: str, call: Callable[[], object]) -> None:
    # Clock kept: it guards backtracking inside the regex engine, which a count cannot see.
    # No count sees it: 0 to 392 steps (measured 2026-12-04) on inputs of 200,004 to
    # 320,000 characters, in all 12 cases, because the cost is inside one regex call. No text
    # check replaces it either: every case runs a pattern with an unbounded repeat or a
    # group the text check refuses to read (for example _H1, ``[ \t]+(.+)``), and no
    # function here cuts its input first, so the check would fail the shipped code.
    # Mutant tried: _H1 as ``[ \t]+(.+?)[ \t]*`` took 137.3 seconds and fails this clock.
    assert _cpu_seconds(call) < LIMIT_S, name


def test_the_decision_shaped_filter_still_reads_a_replace_with_title() -> None:
    assert adr_shape.is_decision_shaped_title("Replace the queue with a topic")
    assert adr_shape.is_decision_shaped_title("replaces eo-inference with the per-copy engine")
    assert not adr_shape.is_decision_shaped_title("Replace the queue")


def test_the_pr_reference_still_comes_off_a_title() -> None:
    assert adr_locate.adr_title("pr", "feat(api): Adopt gRPC   (#12)") == "Adopt gRPC"
    assert adr_shape.is_decision_commit("Adopt gRPC for every internal service (#42)")
    assert not adr_shape.is_decision_commit("Release 5.9.0 (#42)")


@pytest.mark.parametrize(
    ("subject", "is_decision"),
    [
        ("Added docs/architecture/overview.md", False),
        ("Modified 2 files in the build output", True),
        ("Added a new retry policy for the queue", True),
    ],
)
def test_a_file_action_subject_is_still_told_from_a_decision(
    subject: str, is_decision: bool
) -> None:
    assert adr_shape.is_decision_commit(subject) is is_decision


def test_a_closing_mark_and_a_field_segment_still_come_off_a_log_title() -> None:
    entries = adr_log.split_decision_log(
        "## D17 - Use pnpm everywhere ##\n\nBecause it is faster.\n"
    )
    assert entries[0].title == "D17 - Use pnpm everywhere"
    ledger = adr_log.split_decision_log("D5 | status: test | Keep one lockfile\n\nWhy.\n")
    assert ledger[0].title == "D5 Keep one lockfile"


def test_a_commit_subject_is_cut_at_1000_characters() -> None:
    raw = b"tree " + b"0" * 40 + b"\n\n" + b"S" * 5000 + b"\n\nbody\n"
    record = adr_commits.parse_commit_object("a" * 40, raw)
    assert len(record.subject) == adr_commits.MAX_SUBJECT_CHARS == 1000


def test_a_commit_body_is_cut_at_64_kib() -> None:
    raw = b"tree " + b"0" * 40 + b"\n\nSubject\n\n" + b"b" * 200_000 + b"\n"
    record = adr_commits.parse_commit_object("a" * 40, raw)
    assert len(record.body) == adr_commits.MAX_BODY_CHARS == 64 * 1024


def _pr(**over: object) -> dict[str, object]:
    base: dict[str, object] = {
        "number": 9,
        "title": "Adopt Postgres instead of MySQL",
        "body": "Because the team already runs Postgres in production for the billing system.",
        "url": "https://github.com/o/r/pull/9",
        "merged_at": "2026-03-04T10:00:00Z",
        "author": {"login": "ada"},
    }
    return {**base, **over}


def test_a_pull_request_title_is_cut_at_1000_and_its_body_at_64_kib() -> None:
    long_title = "Adopt " + "x" * 5000
    long_body = "Because the team already runs Postgres in production. " * 4000
    rows = adr_commits.select_prs([_pr(title=long_title, body=long_body)], {})
    assert len(long_body) > 64 * 1024 and len(rows) == 1
    assert len(rows[0].title) == 1000
    assert len(rows[0].body) == 64 * 1024


def test_prs_json_over_16_mib_is_refused_as_too_large(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = new_repo(tmp_path / "r")
    commit(repo, "Initial work")
    big = tmp_path / "prs.json"
    with big.open("wb") as handle:
        handle.truncate(16 * 1024 * 1024 + 1)
    code = bootstrap_adr.main(
        ["scan", "--repo", str(repo), "--prs-json", str(big), "--out", str(tmp_path / "s.json")]
    )
    out = json.loads(capsys.readouterr().out)
    assert code == 2 and out["error"] == "config" and "too large" in out["message"]


def test_prs_json_exactly_at_the_limit_is_read_and_one_byte_over_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bootstrap_adr, "MAX_JSON_BYTES", 64)
    at_limit = write(tmp_path, "at.json", "[]" + " " * 62)
    over = write(tmp_path, "over.json", "[]" + " " * 63)
    assert at_limit.stat().st_size == 64 and over.stat().st_size == 65
    assert bootstrap_adr._read_prs(str(at_limit)) == []
    with pytest.raises(bootstrap_adr.ConfigError, match="too large"):
        bootstrap_adr._read_prs(str(over))


# ---------------------------------------------------------------------------
# E1 id suppression
# ---------------------------------------------------------------------------


_SCRIPTS = Path(adr_docs.__file__).parent
_NAMES_ID_LOOKUPS = 250
_SMALL_CORPUS, _LARGE_CORPUS = 250, 500  # ADR files, so twice the ids to search
# A set lookup costs the same on any corpus. Measured on 250 and 500 files (2026-12-04): 1750
# steps for 250 lookups on both, 1.0 times. A scan of every known id costs 1.98 times. The bound
# sits between, so a lookup that grows with the corpus fails and a flat one has room.
_FLAT_GROWTH = 1.5

NamesId = Callable[[adr_docs.ExistingAdrs, str], bool]


def _names_id_steps(files: int, names_id: NamesId, *roots: Path) -> int:
    texts = [(f"a{i}.md", ("lorem ipsum dolor " * 60) + f" D-{i}") for i in range(files)]
    existing = adr_docs.ExistingAdrs(texts)
    if not names_id(existing, f"D-{files - 1}") or names_id(existing, "X-0"):
        pytest.fail("names_id must find an id the corpus names and miss one it does not")
    misses = range(_NAMES_ID_LOOKUPS)
    return steps_in(lambda: [names_id(existing, f"X-{i}") for i in misses], *roots)


def _assert_names_id_cost_is_flat(names_id: NamesId, *roots: Path) -> None:
    small, large = (
        _names_id_steps(files, names_id, *roots) for files in (_SMALL_CORPUS, _LARGE_CORPUS)
    )
    if small < _NAMES_ID_LOOKUPS:
        pytest.fail(f"the meter counted {small} steps for {_NAMES_ID_LOOKUPS} lookups")
    if large > _FLAT_GROWTH * small:
        pytest.fail(
            f"names_id cost grows with the corpus: {small} steps on {_SMALL_CORPUS} files, "
            f"{large} on {_LARGE_CORPUS}, over the {_FLAT_GROWTH} times bound"
        )


def test_names_id_stays_fast_over_a_large_adr_corpus() -> None:
    _assert_names_id_cost_is_flat(adr_docs.ExistingAdrs.names_id, _SCRIPTS)


def test_the_names_id_step_bound_fails_when_each_lookup_scans_every_known_id(
    tmp_path: Path,
) -> None:
    """Negative control: the same check, on the shipped module with its set lookup removed.

    The old clock (2000 files, 2000 lookups, under one second) ran 0.31 seconds on this mutant
    on 2026-12-04 and passed it, so it guarded nothing here.
    """
    lookup = "return ident.lower() in self.ids"
    source = Path(adr_docs.__file__).read_text(encoding="utf-8")
    if source.count(lookup) != 1:
        pytest.fail("the lookup moved: point this control at it again")
    mutant_file = tmp_path / "adr_docs_scan.py"
    mutant_file.write_text(
        source.replace(lookup, "return any(ident.lower() == known for known in self.ids)"),
        encoding="utf-8",
    )
    spec = importlib.util.spec_from_file_location("adr_docs_scan", mutant_file)
    if spec is None or spec.loader is None:
        pytest.fail("the mutant module did not load")
    mutant = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mutant)  # the mutant answers as the shipped module does, slower
    scan = mutant.ExistingAdrs.names_id
    # "Failed: names_id cost grows" below means the meter no longer sees the id scan.
    with pytest.raises(pytest.fail.Exception, match="names_id cost grows"):
        _assert_names_id_cost_is_flat(scan, tmp_path)


@pytest.mark.parametrize(
    ("ident", "text", "expected"),
    [
        ("D-001", "see d-001.", True),
        ("D1", "(D1)", True),
        ("D-001", "see D-0010", False),
        ("D-001", "x-D-001", False),
        ("D-001", "D-001.md says so", True),
        ("v1.2", "the v1.2 rule (v1.2).", True),
        ("v1.2", "v1.25 is newer", False),
    ],
)
def test_names_id_keeps_the_whole_word_rule(ident: str, text: str, expected: bool) -> None:
    assert adr_docs.ExistingAdrs([("a.md", text)]).names_id(ident) is expected


# ---------------------------------------------------------------------------
# One locate_folders call per scan
# ---------------------------------------------------------------------------


def test_scan_locates_the_adr_folders_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = new_repo(tmp_path / "r")
    write(repo, "docs/adr/0001-first.md", "# 1. First\n")
    commit(repo, "Initial work")
    calls: list[Path] = []
    real = adr_locate.locate_folders

    def counting(root: Path) -> tuple[list[tuple[str, str]], bool]:
        calls.append(root)
        found: tuple[list[tuple[str, str]], bool] = real(root)
        return found

    monkeypatch.setattr(adr_locate, "locate_folders", counting)
    monkeypatch.setattr(adr_scan, "locate_folders", counting)
    payload = adr_scan.scan(repo, "HEAD", 10, None, None)
    assert len(calls) == 1
    assert payload["adr_folders"] == ["docs/adr"]


def _fence_calls(text: str) -> str:
    return repr(
        (
            adr_docs.split_into_sections(text),
            adr_docs.lines_outside_fences(text),
            adr_log.split_decision_log(text),
        )
    )


def _identity_calls(text: str) -> str:
    existing = adr_docs.ExistingAdrs([("a.md", text)])
    return repr((existing.ids, existing.names((), (text,), None)))


# The inputs whose cost is Python loops (the fence tracker's text3, 483,218 steps, and the
# identity patterns' text2, 1,016,224), counted in steps. Twice the size costs 1.95 to 2.0 times
# the steps as shipped, and 3.7 to 3.8 times with a loop that rescans. Regex cost on these two
# inputs is no longer clocked: the fence tracker's text0 to text2 keep a clock on 64 KiB lines
# for the same patterns, and no pattern mutant slowed the identity URL (_PR_PAGE as
# `(?:/[^/]+)+` or `.*` ran in 0.02 s). No regex mutant was tried on text3.
_STEP_CASES: dict[str, tuple[Callable[[int], str], Callable[[str], str]]] = {
    "fence tracker": (lambda count: ("```\n" + "#" * 64 + "\n") * count, _fence_calls),
    "identity patterns": (
        lambda count: "https://github.com/" + "a/" * count + "pull/1?x",
        _identity_calls,
    ),
}
_SMALL, _LARGE = 250, 500
_LINEAR_GROWTH = 2.2


def _steps(case: str, count: int) -> int:
    make, calls = _STEP_CASES[case]
    text = make(count)
    return steps_in(lambda: calls(text), _SCRIPTS)


def _assert_steps_double(case: str) -> None:
    small, large = _steps(case, _SMALL), _steps(case, _LARGE)
    if small < _SMALL:
        pytest.fail(f"{case}: the meter counted {small} steps for {_SMALL}, nothing ran")
    if large > _LINEAR_GROWTH * small:
        pytest.fail(
            f"{case} is not linear: {small} steps for {_SMALL}, {large} for {_LARGE}, "
            f"over the {_LINEAR_GROWTH} times bound"
        )


@pytest.mark.parametrize("case", _STEP_CASES)
def test_the_python_loops_over_hostile_input_grow_in_linear_steps(case: str) -> None:
    _assert_steps_double(case)


def _rescanning(source: str, depth: int = 1) -> tuple[str, str]:
    pad = "    " * depth
    old = f"{pad}for {source}:\n"
    return (
        old,
        f"{pad}seen: list[str] = []\n{old}{pad}    seen.append(1)\n{pad}    sum(1 for _ in seen)\n",
    )


# One loop of the shipped code, and what replaces it: a rescan of the items seen so far on every
# item. The answers stay the same and the steps turn quadratic. Each loop has its own control.
_LINES = 'line in {}.replace("\\r\\n", "\\n").split("\\n")'
_CONTROLS = [
    ("fence tracker", adr_docs, "lines_outside_fences", _rescanning(_LINES.format("text"))),
    ("fence tracker", adr_docs, "split_into_sections", _rescanning(_LINES.format("content"))),
    ("fence tracker", adr_log, "_blocks", _rescanning(_LINES.format("content"))),
    ("identity patterns", adr_docs, "ExistingAdrs", _rescanning("run in _ID_RUN.findall(text)", 3)),
]


@pytest.mark.parametrize("control", _CONTROLS, ids=[f"{row[0]} in {row[2]}" for row in _CONTROLS])
def test_the_step_bound_fails_on_a_mutant_that_rescans(
    control: tuple[str, ModuleType, str, tuple[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    case, module, name, rescan = control
    make, calls = _STEP_CASES[case]
    text = make(40)
    expected = calls(text)
    monkeypatch.setattr(module, name, mutant_of(module, name, *rescan))
    if calls(text) != expected:
        pytest.fail("the mutant changes the answers, not only the cost")
    # "DID NOT RAISE" below means the meter no longer sees this loop: the check is blind.
    with pytest.raises(pytest.fail.Exception, match="is not linear"):
        _assert_steps_double(case)
