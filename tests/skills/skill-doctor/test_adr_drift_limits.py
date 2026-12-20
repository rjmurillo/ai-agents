"""adr_drift.py limits: wide number gaps, refused folders, the size cap, and comment parsing."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import adr_checks
import adr_corpus
import adr_drift
import adr_history
import adr_text
import pytest
from adr_drift_helpers import kinds, run_cli, scan, seeded_repo, symlink_or_skip

from tests.step_meter import steps_in

# About 40x the slowest measured case (0.26 s), so a loaded CI runner does not fail a
# linear pattern, while a quadratic one on 200,000 characters still takes minutes.
LINEAR_SECONDS = 10
# Step bounds, not seconds: a loaded runner cannot change a count. Twice the input costs twice
# the steps when the code is linear (measured 1.97 to 1.99) and four times when it rescans
# (3.91 to 3.99). A walk that stops at its cap costs the same at any size (1.00; listing every
# number measured 7.88 at eight times the gap).
LINEAR_GROWTH = 2.2
FLAT_GROWTH = 1.5
# Each check: the two input sizes, the growth bound, and the fewest steps a working run takes.
GAP_CHECK = ((1000, 8000), FLAT_GROWTH, adr_checks.GAP_EVIDENCE_CAP)
STRIP_CHECK = ((250, 500), LINEAR_GROWTH, 250)
LINK_CHECK = ((100, 200), LINEAR_GROWTH, 100)
BLANK_RUN = 50_000
# The separator regex is handed the next line after its blanks are stripped: one character here.
MAX_SEPARATOR_INPUT = 100


def _call(module, name, *args, **kwargs):
    """Call the function `name` of `module`, private or not.

    Returns:
        What the function returns.
    """
    return getattr(module, name)(*args, **kwargs)


def _growth_problem(run, module, sizes, bound, floor):
    """Count the steps `run(module, size)` takes inside `module`'s folder at two sizes.

    Returns:
        An empty string, or why the counts are under `floor` or grow by more than `bound`.
    """
    root = Path(module.__file__).parent
    low, high = (steps_in(lambda size=size: run(module, size), root) for size in sizes)
    if low < floor:
        return f"only {low} steps ran in {root.name} at size {sizes[0]}: the meter sees nothing"
    if high > bound * low:
        return f"{low} steps at size {sizes[0]}, {high} at {sizes[1]}: over the {bound} times bound"
    return ""


def _check_fails(problem, expected):
    """Fail unless `problem` is a failure that names `expected`, not some other breakage."""
    if expected not in problem:
        pytest.fail(f"the check should fail on the mutant with {expected!r}, got {problem!r}")


def _check_same_output(original, mutant, name, *args, **kwargs):
    if _call(mutant, name, *args, **kwargs) != _call(original, name, *args, **kwargs):
        pytest.fail(f"the mutant changed the output of {name}, not only its cost")


def _mutant(module, old, new):
    """Load `module`'s own source with the one expression `old` changed to `new`, as a copy.

    The copy keeps the file name, so the step meter counts it as the same code.

    Returns:
        The mutant module.
    """
    path = Path(module.__file__)
    source = path.read_text(encoding="utf-8")
    if source.count(old) != 1:
        pytest.fail(f"{old!r} is not in {path.name} exactly once: point this control at it again")
    loader = importlib.machinery.SourceFileLoader(f"{module.__name__}_mutant", str(path))
    code = compile(source.replace(old, new), str(path), "exec", dont_inherit=True)
    loader.get_code = lambda _name: code  # skips the cached bytecode of the real module
    mutant = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    sys.modules[loader.name] = mutant  # a dataclass in the module looks its module up here
    try:
        loader.exec_module(mutant)
    finally:
        del sys.modules[loader.name]
    return mutant


def test_a_wide_number_gap_is_counted_without_listing_every_number(tmp_path, capsys):
    repo = seeded_repo(
        tmp_path / "repo",
        {"docs/adr/0001-a.md": "# 1. A\n", "docs/adr/999999-b.md": "# 999999. B\n"},
    )

    result = scan(capsys, repo)

    (gap,) = kinds(result, "adr-number-gap")
    assert gap["evidence"]["missing_count"] == 999_997
    assert gap["evidence"]["missing"] == list(range(2, 52))
    assert gap["evidence"]["truncated"] is True


def _gap_folder(span):
    files = [SimpleNamespace(number=1), SimpleNamespace(number=span)]
    return SimpleNamespace(files=files, rel="docs/adr")


def _run_gaps(module, span):
    _call(module, "_gaps", _gap_folder(span))


def test_a_wide_number_gap_costs_the_same_steps_at_any_width():
    # Counted, not listed: eight times the gap must not cost more steps than the evidence cap.
    problem = _growth_problem(_run_gaps, adr_checks, *GAP_CHECK)

    if problem:
        pytest.fail(problem)


def test_the_gap_step_bound_fails_when_every_missing_number_is_listed():
    """Negative control: the walk builds the whole list and slices it, with the same output."""
    missing = "(n for n in range(numbers[0], numbers[-1]) if n not in present)"
    walk = f"islice({missing}, GAP_EVIDENCE_CAP)"
    listed = f"list{missing}[:GAP_EVIDENCE_CAP]"
    mutant = _mutant(adr_checks, walk, listed)

    _check_same_output(adr_checks, mutant, "_gaps", _gap_folder(5000))
    _check_fails(_growth_problem(_run_gaps, mutant, *GAP_CHECK), "times bound")


def test_a_name_with_more_than_six_digits_is_unparseable_not_numbered(tmp_path, capsys):
    repo = seeded_repo(
        tmp_path / "repo",
        {"docs/adr/0001-a.md": "# 1. A\n", "docs/adr/1700000000-notes.md": "# Notes\n"},
    )

    result = scan(capsys, repo)

    assert [f["evidence"]["path"] for f in kinds(result, "adr-unparseable-name")] == [
        "docs/adr/1700000000-notes.md"
    ]
    assert kinds(result, "adr-number-gap") == []


def test_the_bootstrap_only_folder_docs_adrs_is_found(tmp_path, capsys):
    repo = seeded_repo(tmp_path / "repo", {"docs/adrs/0001-use-uv.md": "# 1. Use uv\n"})

    result = scan(capsys, repo)

    assert kinds(result, "no-adr-directory") == []
    assert [d["path"] for d in result["locate"]["adr_dirs"]] == ["docs/adrs"]


def test_a_refused_folder_suppresses_the_create_a_folder_fix(tmp_path, capsys):
    outside = tmp_path / "shared-adrs"
    outside.mkdir()
    (outside / "0001-a.md").write_text("# 1. A\n", encoding="utf-8")
    repo = seeded_repo(tmp_path / "repo", {"README.md": "x\n"})
    (repo / "docs").mkdir()
    symlink_or_skip(repo / "docs" / "adr", outside)

    out = tmp_path / "out" / "scan.json"
    code, stdout, err = run_cli(capsys, "scan", "--repo", str(repo), "--out", str(out))

    assert code == 0, err
    assert "rejected: 1" in stdout
    result = scan(capsys, repo, name="again.json")
    assert kinds(result, "no-adr-directory") == []
    assert result["locate"]["rejected"] == [
        {"path": "docs/adr", "reason": "resolves outside the repository"}
    ]


def test_a_repo_with_no_folder_and_nothing_refused_still_gets_the_create_fix(tmp_path, capsys):
    repo = seeded_repo(tmp_path / "repo", {"README.md": "x\n"})

    result = scan(capsys, repo)

    assert len(kinds(result, "no-adr-directory")) == 1


def test_a_result_over_the_size_cap_exits_2_and_writes_nothing(tmp_path, capsys, monkeypatch):
    repo = seeded_repo(tmp_path / "repo")
    monkeypatch.setattr(adr_drift, "SCAN_MAX_BYTES", 10)
    out = tmp_path / "out" / "scan.json"

    code, _, err = run_cli(capsys, "scan", "--repo", str(repo), "--out", str(out))

    assert code == 2
    assert "over the 10-byte limit" in err and "--since" in err
    assert not out.exists()


def test_the_writer_and_the_reader_share_one_size_limit():
    import report_adr

    assert adr_drift.SCAN_MAX_BYTES == report_adr.MAX_FILE_BYTES == adr_text.SCAN_MAX_BYTES


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("accepted # note", "accepted"),
        ("accepted\t# note", "accepted"),
        ("'quoted' # note", "quoted"),
        ("a#b", "a#b"),
        ("#leading", "#leading"),
        ("plain", "plain"),
        ("", ""),
    ],
)
def test_strip_comment_drops_a_comment_after_whitespace_only(raw, expected):
    assert adr_text._strip_comment(raw) == expected


def _run_strip(module, size):
    _call(module, "_strip_comment", "x" + " " * size + "y")


def test_strip_comment_is_linear_on_a_long_blank_run():
    problem = _growth_problem(_run_strip, adr_text, *STRIP_CHECK)

    if problem:
        pytest.fail(problem)


def test_the_strip_comment_step_bound_fails_when_each_blank_rescans_the_value():
    """Negative control: every blank also counts the rest of the value, with the same output."""
    scan_each = 'value[index] == "#" and value[index - 1].isspace()'
    mutant = _mutant(adr_text, scan_each, "sum(1 for _ in value[index:]) > 0 and " + scan_each)

    _check_same_output(adr_text, mutant, "_strip_comment", "a  # b")
    _check_fails(_growth_problem(_run_strip, mutant, *STRIP_CHECK), "times bound")


def test_an_adr_dir_naming_a_missing_folder_still_gets_the_create_fix(tmp_path, capsys):
    repo = seeded_repo(tmp_path / "repo", {".adr-dir": "doc/adr\n"})

    result = scan(capsys, repo)

    assert len(kinds(result, "no-adr-directory")) == 1
    assert [r["path"] for r in result["locate"]["rejected"]] == [".adr-dir"]


OPEN_LINKS = pytest.mark.parametrize(
    "unit", ["[x](a", '[x](a "'], ids=["open-links", "open-titles"]
)
NAMED_ADR = " docs/adr/0007-x.md"


def _run_links(module, unit, count):
    _call(module, "adr_refs", unit * count, include_paths=True)


@OPEN_LINKS
def test_path_scanning_is_linear_on_open_links_and_titles(unit):
    problem = _growth_problem(lambda m, n: _run_links(m, unit, n), adr_text, *LINK_CHECK)

    if problem:
        pytest.fail(problem)


@OPEN_LINKS
def test_the_link_step_bound_fails_when_each_path_run_rescans_the_line(unit):
    """Negative control: each path run also counts the whole line, with the same output."""
    cut = 'end = run.lower().rfind(".md")'
    mutant = _mutant(adr_text, cut, cut + " + 0 * sum(1 for _ in text)")

    _check_same_output(adr_text, mutant, "adr_refs", unit * 3 + NAMED_ADR, include_paths=True)
    problem = _growth_problem(lambda m, n: _run_links(m, unit, n), mutant, *LINK_CHECK)
    _check_fails(problem, "times bound")


@pytest.mark.parametrize(
    "line",
    ["[" * 200_000, "a" * 200_000, "[x](a" * 40_000, '[x](a "' * 30_000],
    ids=["brackets", "path-run", "open-links", "open-titles"],
)
def test_link_and_path_parsing_is_linear_on_a_hostile_line(line):
    # Clock kept: a line of brackets, a path-like run and unclosed links stay linear. No count
    # sees it: 87 steps on 200,000 brackets and 100 on 200,000 path characters, the cost is
    # inside one regex call. A text check of INLINE_LINK (a link text never spans `[`) passes a
    # mutant that changes its leading `\[` to `\[+`, which ran past 90 s on the brackets line. A
    # count of unbounded repeats cannot see the path-run mutant that swaps the path scan back to
    # the old `[\w./-]+\.md` regex (87 s): it takes 11 steps on a 250-character run, shipped
    # takes 24. Open links keep their clock for the same reason: the target class of INLINE_LINK
    # as `\S+` costs 0.56 s on 2,000 open links and 2.2 s on 4,000, yet it counts the same 2,666
    # and 5,266 steps as shipped at 100 and 200, so the step test above passes it (measured
    # 2026-12-05).
    started = time.monotonic()
    adr_text.adr_refs(line, include_paths=True)
    adr_text.link_targets(line)

    assert time.monotonic() - started < LINEAR_SECONDS


@pytest.mark.parametrize(
    ("line", "targets"),
    [
        ('see [ADR 1](ADR-001-x.md) and [two](./0002-y.md "t")', ["ADR-001-x.md", "./0002-y.md"]),
        ("[a [b](x.md)", ["x.md"]),
        ("[x](<a.md>)", ["a.md"]),
        ("[x]( a.md )", ["a.md"]),
        ("`[x](a.md)` in code", []),
    ],
)
def test_inline_links_keep_their_targets(line, targets):
    assert adr_text.link_targets(line) == targets


def test_an_adr_dir_naming_an_outside_folder_suppresses_the_create_fix(tmp_path, capsys):
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere" / "0001-a.md").write_text("# 1. A\n", encoding="utf-8")
    repo = seeded_repo(tmp_path / "repo", {".adr-dir": "../elsewhere\n"})

    result = scan(capsys, repo)

    assert kinds(result, "no-adr-directory") == []
    assert [r["path"] for r in result["locate"]["rejected"]] == [".adr-dir"]


def test_a_folder_whose_adrs_all_resolve_outside_it_suppresses_the_create_fix(tmp_path, capsys):
    outside = tmp_path / "shared" / "0001-x.md"
    outside.parent.mkdir()
    outside.write_text("# 1. X\n", encoding="utf-8")
    repo = seeded_repo(tmp_path / "repo", {"README.md": "x\n"})
    (repo / "docs" / "adr").mkdir(parents=True)
    symlink_or_skip(repo / "docs" / "adr" / "0001-x.md", outside)

    result = scan(capsys, repo)

    assert kinds(result, "no-adr-directory") == []
    assert result["locate"]["rejected"] == [
        {"path": "docs/adr/0001-x.md", "reason": "resolves outside the folder"}
    ]


@pytest.mark.parametrize(
    ("pattern", "line"),
    [
        (adr_text.ADR_REF, "ADR-" + "0" * 200_000 + "x"),
        (adr_checks.SUPERSEDED_BY_TEXT, "supersed" * 25_000),
        (adr_history.VERB_THEN_ADR, "drop" * 12_500),
        (adr_history.ADR_THEN_VERB, "ADR-" + "0" * 200_000 + "x"),
    ],
    ids=["adr-ref", "superseded-by", "verb-then-adr", "adr-then-verb"],
)
def test_adr_reference_patterns_are_linear_on_a_hostile_line(pattern, line):
    # Clock kept: the four patterns stay linear on one hostile line. No count sees it: 0 steps on
    # inputs of 50,000 to 200,000 characters, the cost is inside one regex call. An all-bounded
    # quantifier check fails the shipped patterns (1, 3, 1 and 1 unbounded repeats), and a count
    # of them misses a slow mutant (ADR_REF with `(?:ADR-)?` for `\bADR-` keeps the count at 1);
    # that mutant ran past 50 s here, so this clock fails it.
    started = time.monotonic()
    pattern.findall(line)

    assert time.monotonic() - started < LINEAR_SECONDS


def _separator_problem(module, monkeypatch):
    """Run a status row above a long blank line through `module`, spying on the separator regex.

    Returns:
        An empty string, or what the separator regex was handed when it saw the blanks.
    """
    seen = []
    real = module.TABLE_SEPARATOR

    def match(text):
        seen.append(len(text))
        return real.match(text)

    monkeypatch.setattr(module, "TABLE_SEPARATOR", SimpleNamespace(match=match))
    lines = ["| Status | Accepted |", " " * BLANK_RUN + "x"]
    status = module.doc_status({}, lines, 0)
    if status != "accepted":
        return f"the status was {status!r}"
    if not seen or max(seen) > MAX_SEPARATOR_INPUT:
        return f"the separator regex was handed strings of {seen} characters"
    return ""


def test_a_status_row_above_a_long_blank_line_is_linear(monkeypatch):
    # 50,000 blanks: the old two-run separator pattern took about 28 s here. The separator regex
    # must see the line after its blanks are stripped, whatever its pattern. It is the only
    # regex that reads that line: `prose_lines` only strips and slices it. The old clock also saw
    # a Python loop over the blanks, and this check does not: doc_status runs 234 steps at 5,000
    # and at 50,000 blanks (measured 2026-12-05), so no such loop exists today. It also sees only
    # the separator regex: a new regex in `prose_lines` that reads the blanks passes this check.
    # No such regex exists today (a review sweep of every pattern mutant on 2026-12-05 found none).
    problem = _separator_problem(adr_text, monkeypatch)

    if problem:
        pytest.fail(problem)


def test_the_separator_check_fails_when_the_blanks_reach_the_separator_regex(monkeypatch):
    """Negative control: the next line goes to the regex unstripped. The old clock passed this."""
    mutant = _mutant(adr_text, "following.lstrip()", "following")

    _check_fails(_separator_problem(mutant, monkeypatch), "was handed")


def test_h1_and_h2_parsing_is_linear_on_a_hostile_line():
    # Clock kept: the H1 number and H2 title regexes stay linear on one hostile line. No count
    # sees it: 122 steps on a 200,000 character input, the cost is inside one regex call. Both
    # patterns are literals inside the functions, so no pattern object or input cap is there to
    # check. Two mutants ran past 45 s here, so this clock fails them: `\d{1,6}` as `\d+` in
    # the H1 pattern, and a lazy `^##\s+(.*?)\s*#*\s*$` in place of the rstrip calls.
    doc = SimpleNamespace(lines=["## a" + " " * 20_000 + "b"], body_start=0)

    started = time.monotonic()
    adr_text.h1_number("# ADR-" + "0" * 200_000 + "x")
    headings = list(adr_corpus._h2_headings(doc))

    assert time.monotonic() - started < LINEAR_SECONDS
    assert headings == ["a" + " " * 20_000 + "b"]


@pytest.mark.parametrize(
    ("line", "heading"),
    [
        ("## Status", "Status"),
        ("## Status ##  ", "Status"),
        ("## C# notes", "C# notes"),
        ("##   ", None),
        ("### Deeper", None),
    ],
)
def test_h2_headings_drop_closing_marks_and_blanks(line, heading):
    doc = SimpleNamespace(lines=[line], body_start=0)

    assert list(adr_corpus._h2_headings(doc)) == ([heading] if heading else [])


@pytest.mark.parametrize(
    ("text", "refs"),
    [
        ("see ADR-007 and ADR-12", [(7, None), (12, None)]),
        ("ADR-000000012", [(12, None)]),
        ("ADR-1234567 has seven digits", []),
        ("xADR-1", []),
        ("[ADR-2](changes.md)", [(2, None)]),
        ("[ADR-2](https://example.test/record)", [(2, None)]),
        ("[ADR-2](../rfcs/ADR-007-old.md) and ADR-2", [(2, None), (7, "../rfcs/ADR-007-old.md")]),
        ("[ADR-3 `array[0]`](../rfcs/ADR-007-old.md)", [(7, "../rfcs/ADR-007-old.md")]),
    ],
)
def test_adr_references_keep_exact_paths_and_parse_bare_numbers(text, refs):
    assert adr_text.adr_refs(text, include_paths=False) == refs


def test_a_link_title_with_brackets_keeps_its_target():
    assert adr_text.link_targets('[x](a.md "see [1]")') == ["a.md"]


def test_a_huge_bare_number_in_frontmatter_is_ignored_not_fatal(tmp_path, capsys):
    huge = "9" * 5_000
    text = f"---\nstatus: accepted\nsuperseded-by: {huge}\n---\n\n# 1. A\n"
    repo = seeded_repo(tmp_path / "repo", {"docs/adr/0001-a.md": text})
    out = tmp_path / "out" / "scan.json"

    code, _, err = run_cli(capsys, "scan", "--repo", str(repo), "--out", str(out))

    assert code == 0, err
    assert out.is_file()


@pytest.mark.parametrize(
    ("value", "refs"),
    [
        ("12", [(12, None)]),
        ("000012", [(12, None)]),
        ("1234567", []),
        ("9" * 5_000, []),
        ("../old%20records/ADR-007-old.md", [(7, "../old records/ADR-007-old.md")]),
        ("../old records/ADR-007-old.MD", [(7, "../old records/ADR-007-old.MD")]),
        ("../old+records/ADR-007-old.md", [(7, "../old+records/ADR-007-old.md")]),
        ("../adr/ADR-002-caf%E9.md", [(2, "../adr/ADR-002-caf\udce9.md")]),
        ("ADR-7 and ../rfcs/ADR-009-old.md", [(7, None), (9, "../rfcs/ADR-009-old.md")]),
        (r"\docs\adr\ADR-007-old.md", [(7, None)]),
        (r"\\other\share\ADR-007-old.md", [(7, None)]),
        (
            "../rfcs/ADR-007-old.md, then by ../rfcs/ADR-009-old.md",
            [(7, "../rfcs/ADR-007-old.md"), (9, "../rfcs/ADR-009-old.md")],
        ),
    ],
)
def test_frontmatter_accepts_whole_numbers_and_relative_paths(value, refs):
    assert adr_text.frontmatter_refs(value) == refs
