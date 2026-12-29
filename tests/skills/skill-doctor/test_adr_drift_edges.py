"""adr_drift.py supersession edges: frontmatter shapes, prose labels, links, dedupe, lines."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import adr_corpus
import adr_supersession
import adr_text as text_module
import pytest
from adr_drift_helpers import adr_path, adr_text, commit, kinds, scan, seeded_repo, symlink_or_skip

from tests.lib.expectations import expect_equal

NNNN_DIR = "docs/adr"


def _raw(number: int, front: str = "", status: str = "accepted", extra: str = "") -> str:
    head = f"---\n{front}---\n\n" if front else ""
    return f"{head}# ADR-{number:03d}: T\n\n## Status\n\n{status}\n\n## Context\n\n{extra}\n"


def _scan(tmp_path: Path, capsys, files: dict[str, str]) -> dict[str, Any]:
    return scan(capsys, seeded_repo(tmp_path / "repo", files))


def _missing(result: dict[str, Any]) -> list[dict[str, Any]]:
    return kinds(result, "adr-supersedes-missing-target")


def _numbers(result: dict[str, Any]) -> list[int]:
    return sorted(f["evidence"]["number"] for f in _missing(result))


@pytest.mark.parametrize(
    "front",
    [
        "supersedes: ADR-777\n",
        "supersedes: [ADR-777]\n",
        "supersedes:\n  - ADR-777\n",
        "supersedes: [777]\n",
        "supersedes:\n  - 777\n",
        "supersedes: ADR-777-old.md\n",
        "supersedes: ../architecture/ADR-777-old.md\n",
        "supersedes: [ADR-777](ADR-777-old.md)\n",
    ],
    ids=[
        "scalar",
        "flow-list",
        "block-list",
        "flow-bare-int",
        "block-bare-int",
        "filename",
        "relative-path",
        "markdown-link",
    ],
)
def test_frontmatter_shapes_each_yield_one_edge_to_777(tmp_path, capsys, front):
    files = {adr_path(1): _raw(1, front)}

    assert _numbers(_scan(tmp_path, capsys, files)) == [777]


@pytest.mark.parametrize(
    "front",
    ["supersedes: 2024-01-15\n", "date: 2025-03-04\nsupersedes: []\n", "supersedes: null\n"],
    ids=["date-value", "date-key", "null"],
)
def test_dates_and_null_in_frontmatter_are_not_edges(tmp_path, capsys, front):
    files = {adr_path(1): _raw(1, front)}

    assert _numbers(_scan(tmp_path, capsys, files)) == []


def test_unclosed_frontmatter_is_read_as_prose_and_does_not_crash(tmp_path, capsys):
    files = {adr_path(1): "---\nsupersedes: ADR-777\n# ADR-001: T\n\n## Status\n\naccepted\n"}

    found = _missing(_scan(tmp_path, capsys, files))

    assert [(f["evidence"]["number"], f["evidence"]["line"]) for f in found] == [(777, 2)]


def test_madr_frontmatter_status_superseded_by_is_an_edge_on_the_status_line(tmp_path, capsys):
    front = "title: x\nstatus: superseded by ADR-777\n"
    files = {adr_path(1): _raw(1, front, status="superseded by ADR-777")}

    found = _missing(_scan(tmp_path, capsys, files))

    assert [f["evidence"]["number"] for f in found] == [777]
    assert found[0]["evidence"]["line"] == 3


def test_a_frontmatter_finding_carries_the_line_of_its_key(tmp_path, capsys):
    front = "title: x\ndate: 2025-01-01\nsupersedes: ADR-777\n"
    files = {adr_path(1): _raw(1, front)}

    found = _missing(_scan(tmp_path, capsys, files))

    assert found[0]["evidence"]["line"] == 4


@pytest.mark.parametrize(
    "line",
    ["Supersedes: ADR-777", "- **Supersedes:** ADR-777", "Status: Superseded by ADR-777"],
    ids=["label", "bold-list-label", "inline-status"],
)
def test_prose_labels_are_edges(tmp_path, capsys, line):
    files = {adr_path(1): _raw(1, extra=line)}

    found = _missing(_scan(tmp_path, capsys, files))

    assert [f["evidence"]["number"] for f in found] == [777]
    assert found[0]["evidence"]["line"] is not None


def test_a_linked_status_line_gives_one_finding_not_two(tmp_path, capsys):
    files = {adr_path(1): _raw(1, status="Superseded by [ADR-777](ADR-777-x.md)")}

    assert len(_missing(_scan(tmp_path, capsys, files))) == 1


def test_the_same_edge_in_frontmatter_and_prose_is_one_finding(tmp_path, capsys):
    files = {adr_path(1): _raw(1, "supersedes: ADR-777\n", extra="Supersedes: ADR-777")}

    assert len(_missing(_scan(tmp_path, capsys, files))) == 1


def _plain(number: int, title: str, status: str) -> str:
    return f"# {number}. {title}\n\n## Status\n\n{status}\n\n## Context\n\nc\n"


def _check_supersession(result, expected, *, fixes=False):
    actual = []
    for finding in result["findings"]:
        if finding["kind"] in {"adr-supersedes-missing-target", "adr-supersession-not-reciprocal"}:
            evidence = finding["evidence"]
            detail = finding["suggested_fix"] if fixes else evidence.get("target")
            actual.append((evidence["path"], detail))
    assert actual == expected


@pytest.mark.parametrize("reciprocal", [True, False], ids=["reciprocal", "one-sided"])
def test_adr_tools_link_form(tmp_path, capsys, reciprocal):
    older = f"{NNNN_DIR}/0001-use-x.md"
    status = "Superseded by [2. Use Y](0002-use-y.md)" if reciprocal else "Accepted"
    files = {
        older: _plain(1, "Use X", status),
        f"{NNNN_DIR}/0002-use-y.md": _plain(
            2, "Use Y", "Accepted\n\nSupersedes [1. Use X](0001-use-x.md)"
        ),
    }

    _check_supersession(_scan(tmp_path, capsys, files), [] if reciprocal else [(older, None)])


@pytest.mark.parametrize(
    ("target_name", "front", "body"),
    [
        ("ADR-007-target.md", "", "Supersedes: [old](../rfcs/ADR-007-target.md#status)"),
        ("ADR-007-target.MD", "supersedes: ../rfcs/ADR-007-target.MD\n", ""),
        ("ADR-007-old record.md", "supersedes: '../rfcs/ADR-007-old record.md'\n", ""),
        ("ADR-007-target.md", "status: Superseded by ../rfcs/ADR-007-target.md\n", ""),
    ],
)
def test_supersession_link_uses_the_linked_record(tmp_path, capsys, target_name, front, body):
    target = f"docs/rfcs/{target_name}"
    result = _scan(
        tmp_path,
        capsys,
        {
            "docs/adr/ADR-002-source.md": _raw(2, front, extra=body),
            "docs/adr/ADR-007-local.md": _raw(7),
            target: _raw(7),
        },
    )

    _check_supersession(result, [(target, None)])


@pytest.mark.parametrize(
    ("slug", "url_slug"),
    [
        ("source", "source"),
        pytest.param(
            "caf\udce9",
            "caf%E9",
            marks=pytest.mark.skipif(os.name == "nt", reason="POSIX filename bytes"),
        ),
    ],
)
def test_same_number_cross_folder_back_link_round_trips(tmp_path, capsys, slug, url_slug):
    source = f"docs/adr/ADR-002-{slug}.md"
    target = "docs/rfcs/ADR-002-target.md"
    repo = seeded_repo(
        tmp_path / "repo",
        {source: _raw(2, extra="Supersedes: [old](../rfcs/ADR-002-target.md)"), target: _raw(2)},
    )

    declaration = f"superseded-by: '[ADR-2](../adr/ADR-002-{url_slug}.md)'"
    fix = f"Set `{declaration}` in the frontmatter of {target}."
    _check_supersession(scan(capsys, repo), [(target, fix)], fixes=True)
    updated = _raw(2, declaration + "\n")
    commit(repo, {target: updated}, "docs: apply the suggested back-link")

    _check_supersession(scan(capsys, repo), [])


def test_a_missing_linked_record_does_not_fall_back_by_number(tmp_path, capsys):
    source = "docs/adr/ADR-002-source.md"
    missing = "../rfcs/ADR-007-missing.md"
    result = _scan(
        tmp_path,
        capsys,
        {
            source: _raw(2, f"supersedes: {missing}\n"),
            "docs/adr/ADR-007-local.md": _raw(7),
            "docs/rfcs/ADR-007-other.md": _raw(7),
        },
    )

    _check_supersession(result, [(source, missing)])


@pytest.mark.parametrize("configured", ["", "docs/rfcs", "docs/records"])
def test_supersession_resolves_an_adr_folder_alias(tmp_path, capsys, configured):
    target = "docs/records/ADR-007-target.md"
    source_dir = "docs/records" if configured else "docs/adr"
    files = {
        f"{source_dir}/ADR-002-source.md": _raw(
            2, extra="Supersedes: [old](../rfcs/ADR-007-target.md)"
        ),
        "docs/adr/ADR-007-local.md": _raw(7),
        target: _raw(7),
    }
    if configured:
        files[".adr-dir"] = configured + "\n"
    repo = seeded_repo(tmp_path / "repo", files)
    symlink_or_skip(repo / "docs/rfcs", repo / "docs/records")

    _check_supersession(scan(capsys, repo), [(target, None)])


@pytest.mark.parametrize(
    "ignore_case",
    [
        True,
        False,
    ],
    ids=["case-insensitive", "case-sensitive"],
)
def test_case_variant_matches_when_the_filesystem_resolves_it(
    tmp_path, capsys, monkeypatch, ignore_case
):
    folder = "docs/rfcs"
    target = f"{folder}/ADR-007-target.md"
    repo = seeded_repo(
        tmp_path / "repo",
        {
            "docs/adr/ADR-002-source.md": _raw(
                2, extra="Supersedes: [old](../rfcs/adr-007-target.md)"
            ),
            target: _raw(7),
        },
    )
    lstat = Path.lstat

    def case_insensitive_lstat(path: Path):
        if path.name == "adr-007-target.md":
            if not ignore_case:
                raise FileNotFoundError(path)
            return lstat(repo / target)
        return lstat(path)

    monkeypatch.setattr(Path, "lstat", case_insensitive_lstat)

    expected = (
        [(target, None)]
        if ignore_case
        else [("docs/adr/ADR-002-source.md", "../rfcs/adr-007-target.md")]
    )
    _check_supersession(scan(capsys, repo), expected)


def test_an_unsupported_path_does_not_select_the_markdown_sibling(tmp_path, capsys):
    files = {
        adr_path(1): _raw(1, "supersedes: ADR-007-old.mdx\n"),
        adr_path(7, "old"): _raw(7),
        adr_path(7, "old").removesuffix(".md") + ".mdx": _raw(7),
    }

    _check_supersession(_scan(tmp_path, capsys, files), [])


def test_existing_list_takes_precedence_over_a_null_alias(tmp_path, capsys):
    files = {
        adr_path(1): _raw(1, "superseded-by: null\nsuperseded_by: []\n"),
        adr_path(2): _raw(2, "supersedes: [ADR-001]\n"),
    }

    fix = f"Add `ADR-2` to the existing `superseded_by` list in {adr_path(1)}."
    _check_supersession(_scan(tmp_path, capsys, files), [(adr_path(1), fix)], fixes=True)


def test_suggested_back_edge_preserves_existing_prose_edges(tmp_path, capsys):
    source = adr_path(3)
    files = {
        adr_path(1): _raw(1, status="Superseded by ADR-003"),
        adr_path(2): _raw(2, status="Superseded by ADR-003"),
        source: _raw(3, extra="Supersedes: ADR-001"),
    }
    repo = seeded_repo(tmp_path / "repo", files)

    fix = f"Add `supersedes: ADR-2` to the body of {source}."
    _check_supersession(scan(capsys, repo), [(source, fix)], fixes=True)
    edited = files[source] + "\nSupersedes: ADR-002\n"
    commit(repo, {source: edited}, "docs: add the suggested edge")

    _check_supersession(scan(capsys, repo, name="after.json"), [])


def test_a_plain_link_to_an_unrelated_record_is_not_an_edge(tmp_path, capsys):
    files = {
        adr_path(1): adr_text(1, body="See [ADR-002](ADR-002-decision.md)."),
        adr_path(2): adr_text(2),
    }

    _check_supersession(_scan(tmp_path, capsys, files), [])


def test_edges_lists_one_edge_per_kind_and_number(tmp_path):
    files = {
        adr_path(1): _raw(
            1,
            "supersedes: ADR-777\n",
            status="Superseded by [ADR-5](ADR-005-x.md)",
            extra="Supersedes: ADR-777",
        )
    }
    repo = seeded_repo(tmp_path / "repo", files)
    survey = adr_corpus.find_adr_dirs(repo)

    (doc,) = adr_corpus.read_docs(survey)

    found = adr_supersession.edges(doc)
    assert sorted((e.kind, e.number) for e in found) == [("superseded_by", 5), ("supersedes", 777)]


def test_a_one_line_html_comment_is_not_prose():
    lines = ["<!-- Supersedes [1. Old](0001-old.md) -->", "Live text"]

    assert [text for _, text in text_module.prose_lines(lines)] == ["Live text"]


def test_frontmatter_edges_win_over_a_longer_prose_chain(tmp_path, capsys):
    old = adr_text(1, status="superseded").replace("superseded-by: null", "superseded-by: ADR-002")
    old = old.replace(
        "## Status\n\nsuperseded\n",
        "## Status\n\nSuperseded by ADR-002, which ADR-003 later replaced.\n",
    )
    repo = seeded_repo(
        tmp_path / "repo",
        {
            adr_path(1): old,
            adr_path(2): adr_text(2, status="superseded").replace(
                "supersedes: []", "supersedes: [ADR-001]"
            ),
            adr_path(3): adr_text(3).replace("supersedes: []", "supersedes: [ADR-002]"),
        },
    )

    found = kinds(scan(capsys, repo), "adr-supersession-not-reciprocal")

    assert [f["evidence"]["path"] for f in found] == [adr_path(2)]


@pytest.mark.parametrize(
    "front",
    ["supersedes: []\n", "supersedes: [ ]\n"],
    ids=["empty-list", "spaced-empty-list"],
)
def test_an_empty_frontmatter_list_clears_a_prose_edge_of_that_kind(tmp_path, capsys, front):
    files = {adr_path(1): _raw(1, front, extra="**Supersedes**: ADR-777 (pending validation)")}

    assert _numbers(_scan(tmp_path, capsys, files)) == []


@pytest.mark.parametrize(
    "front",
    ["", "supersedes: null\n", "supersedes:\n", "superseded-by: []\n"],
    ids=["absent", "null", "blank", "other-kind-cleared"],
)
def test_a_prose_edge_survives_when_frontmatter_does_not_clear_its_kind(tmp_path, capsys, front):
    files = {adr_path(1): _raw(1, front, extra="Supersedes: ADR-777")}

    assert _numbers(_scan(tmp_path, capsys, files)) == [777]


def test_a_blank_key_with_list_items_declares_its_edges_over_prose(tmp_path, capsys):
    files = {adr_path(1): _raw(1, "supersedes:\n  - ADR-777\n", extra="Supersedes: ADR-888")}

    assert _numbers(_scan(tmp_path, capsys, files)) == [777]


@pytest.mark.parametrize(
    ("value", "refs"),
    [
        ("12", [(12, None)]),
        ('" 7 "', [(7, None)]),
        ("000012", [(12, None)]),
        ("1234567", []),
        ("9" * 5_000, []),
        ("../old%20records/ADR-007-old.md", [(7, "../old records/ADR-007-old.md")]),
        ('"../old records/ADR-007-old.MD"', [(7, "../old records/ADR-007-old.MD")]),
        ("'old records/ADR-007-old.md'", [(7, "old records/ADR-007-old.md")]),
        ('["../old, records/ADR-007-old.md"]', [(7, "../old, records/ADR-007-old.md")]),
        ('"./ADR-007-pick ADR-008-options.md"', [(7, "./ADR-007-pick ADR-008-options.md")]),
        ('"./ADR-007-old [notes].md"', [(7, "./ADR-007-old [notes].md")]),
        ('"./ADR-007-old options.mdx"', []),
        ("../rfcs/ADR-007-old.mdx", []),
        ("../rfcs/ADR-007-old.md%78", []),
        ("../rfcs/ADR-007-old%2Emdx", []),
        ("[ADR-007](../rfcs/ADR-007-old.mdx)", []),
        ("ADR-007-old.md and notes.md", [(7, "ADR-007-old.md")]),
        ("see ../rfcs/ADR-007-old.md", [(7, "../rfcs/ADR-007-old.md")]),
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
    data, _, _ = text_module.parse_frontmatter(["---", f"supersedes: {value}", "---"])
    items = data["supersedes"]
    item = items if isinstance(items, str) else " ".join(items)
    assert text_module.frontmatter_refs(item) == refs


def _over_cap(number):
    return adr_text(number) + "x" * text_module.ADR_MAX_BYTES


@pytest.mark.parametrize("edge", ["[ADR-002]", "['ADR-002-decision.md']"], ids=["number", "path"])
def test_an_unread_supersession_target_is_not_reported_missing(tmp_path, capsys, edge):
    one = adr_text(1).replace("supersedes: []", f"supersedes: {edge}")

    result = _scan(tmp_path, capsys, {adr_path(1): one, adr_path(2): _over_cap(2)})

    expect_equal(len(result["read_errors"]), 1)
    _check_supersession(result, [])


def test_an_unread_record_is_not_replaced_by_the_same_number_in_another_folder(tmp_path, capsys):
    one = adr_text(1).replace("supersedes: []", "supersedes: [ADR-002]")
    files = {
        "docs/adr/ADR-001-a.md": one,
        "docs/adr/ADR-002-b.md": _over_cap(2),
        "docs/decisions/ADR-002-other.md": adr_text(2),
    }

    _check_supersession(_scan(tmp_path, capsys, files), [])


def test_a_missing_target_is_still_reported_while_another_record_is_unread(tmp_path, capsys):
    one = adr_text(1).replace("supersedes: []", "supersedes: [ADR-009]")

    result = _scan(tmp_path, capsys, {adr_path(1): one, adr_path(2): _over_cap(2)})

    expect_equal(len(kinds(result, "adr-supersedes-missing-target")), 1)
