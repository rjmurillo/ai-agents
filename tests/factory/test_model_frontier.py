"""The command writes, checks and names the files of the model frontier."""

from __future__ import annotations

import csv
from typing import TYPE_CHECKING

import pytest

from scripts.factory.model_frontier import ROUTER, build, fill, main
from tests.factory.model_frontier_helpers import END, START, router_root
from tests.lib.expectations import expect, expect_equal, expect_in

if TYPE_CHECKING:
    from pathlib import Path


def test_the_committed_outputs_are_current() -> None:
    expect_equal(main(["--check"]), 0)


def test_the_chart_labels_every_point_of_the_dataset() -> None:
    chart = build(ROUTER)[ROUTER / "frontier/frontier.svg"]
    rows = csv.DictReader((ROUTER / "frontier/pairs.csv").read_text(encoding="utf-8").splitlines())
    with_point = [row for row in rows if row["position"] != "no outcome"]
    expect_equal(chart.count(" PRs, $"), len(with_point))


@pytest.mark.parametrize("document", ["", START, f"{START}{START}{END}", f"{END}{START}"])
def test_the_document_needs_both_markers_in_order(document: str) -> None:
    with pytest.raises(ValueError, match="frontier:"):
        fill(document, "frontier", "x")


def test_the_command_writes_then_checks_then_finds_a_stale_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = router_root(tmp_path)
    expect_equal(main(["--check", "--root", str(root)]), 1)
    expect(not (root / "frontier/pairs.csv").exists(), "--check wrote a file")
    expect_in("commit the result", capsys.readouterr().err)
    expect_equal(main(["--root", str(root)]), 0)
    expect_equal(capsys.readouterr().out.count("wrote: "), 3)
    expect_equal(main(["--check", "--root", str(root)]), 0)
    text = (root / "FRONTIER.md").read_text(encoding="utf-8")
    expect(text.startswith("before\n") and text.endswith("\nafter\n"), "the prose changed")
    (root / "FRONTIER.md").write_bytes(text.replace("\n", "\r\n").encode())
    expect_equal(main(["--check", "--root", str(root)]), 1)
    expect_equal(main(["--root", str(root)]), 0)
    expect_equal(main(["--check", "--root", str(root)]), 0)
    (root / "frontier/pairs.csv").write_text("old", encoding="utf-8")
    expect_equal(main(["--check", "--root", str(root)]), 1)


def test_the_command_reports_an_input_that_does_not_fit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(main(["--root", str(router_root(tmp_path, "{"))]), 2)
    expect_in("deliveries.jsonl: line 1: ", capsys.readouterr().err)
    expect_equal(main(["--root", str(tmp_path / "absent")]), 2)
    expect_in("FileNotFoundError", capsys.readouterr().err)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("routes: [", "line 1, column 10"),
        ("[]", "router.yaml: the file is not a mapping"),
        ("policy: {tiers: {}}\nroutes: []", "router.yaml: AttributeError"),
        ("policy: {tiers: {}}", "router.yaml: KeyError('routes')"),
    ],
    ids=["not YAML", "a list", "routes is a list", "no routes"],
)
def test_the_command_names_the_router_file_that_does_not_fit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str, message: str
) -> None:
    root = router_root(tmp_path)
    (root / "router.yaml").write_text(text, encoding="utf-8")
    expect_equal(main(["--root", str(root)]), 2)
    expect_in(message, capsys.readouterr().err)


def test_the_command_names_the_document_without_markers(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = router_root(tmp_path)
    (root / "FRONTIER.md").write_text("no markers", encoding="utf-8")
    expect_equal(main(["--root", str(root)]), 2)
    expect_in("FRONTIER.md: the document needs one <!-- verdict:start -->", capsys.readouterr().err)
