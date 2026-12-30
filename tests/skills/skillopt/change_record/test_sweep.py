"""The sweep finds old rule text in each form that a file writes it."""

from __future__ import annotations

import json
import time
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect, expect_equal, expect_in, expect_not_in
from tests.skills.skillopt.change_record.conftest import (
    Check,
    change_record,
    make_record,
)

if TYPE_CHECKING:
    from pathlib import Path

LIMIT_SECONDS = 20
FENCED = "```yaml\nwas: 2026-12-01\nrule: hosted workers go first\n```\n"


def test_a_document_that_states_the_old_rule_is_open(repo: Path, check: Check) -> None:
    (repo / "doc.md").write_text("Intro.\n\nHosted workers go first.\n", encoding="utf-8")
    code, out, _ = check(make_record())
    expect_equal(code, 1)
    expect_in("OPEN retired-text doc.md:3: hosted workers go first", out)
    expect(
        out.endswith("CHANGED_NOT_PROPAGATED: ruling-reversal, 1 open\n"),
        out,
    )


@pytest.mark.parametrize(
    ("text", "line"),
    [
        ("Hosted workers\ngo first.", 1),
        ("Hosted workers\r\ngo first.", 1),
        ("x\n\n> Hosted workers\n> go first.", 3),
        ("x\n# Hosted\n#   workers go first", 2),
        ("// Hosted workers\n// go first", 1),
        ("**Hosted** workers go *first*", 1),
        ("_Hosted workers_ go `first`", 1),
        ("<b>Hosted</b> workers<br/>go first", 1),
        ("\nHosted [workers](docs/w.md) go first", 2),
        ("Hosted [workers][w] go first", 1),
        ("Hosted \u201cworkers\u201d go first", 1),
        ("Hosted\u00a0workers go first", 1),
        ("Ho\u00adsted workers go \ufb01rst", 1),
        ("a = (\n    'Hosted workers '\n    'go first'\n)", 2),
        ('{"prompt": "Rules.\\nHosted workers\\ngo first"}', 1),
        ('{"prompt": "\\"Hosted workers\\" go first"}', 1),
        ("| a | b |\n|---|---|\n| x | Hosted workers go first |", 3),
        ("The [hosted](w.md) <code>work</code>ers go first", 1),
        ("[Hosted worker](w.md)s go first", 1),
        ('{"a": "Hosted\\u00a0workers\\u0020go first"}', 1),
        ("Hosted&nbsp;workers go &#102;irst", 1),
        ("Hosted workers \\\ngo first", 1),
        ("Hosted workers\n>\n>   - go first", 1),
        ("a = (\n    'Hosted workers '\n    f'go first'\n)", 2),
        ("a = (\n    'Hosted workers '\n    + f'go first'\n)", 2),
        ("a = 'Hosted workers ' + \\\n    'go first'", 1),
        ("a = 'Hosted workers ' + \n    'go first'", 1),
        ("a = 'Hosted ' +\n  'workers go first'", 1),
        ("; Hosted workers\n; go first", 1),
        ("Hosted [workers](https://x.test/a_(b)) go first", 1),
        ("~~Hosted~~ workers go first", 1),
    ],
)
def test_a_phrase_is_found_however_the_file_writes_it(
    repo: Path, check: Check, text: str, line: int
) -> None:
    (repo / "doc.md").write_bytes(text.encode("utf-8"))
    code, out, _ = check(make_record())
    expect_equal(code, 1)
    expect_in(f"OPEN retired-text doc.md:{line}: hosted workers go first", out)
    expect_in("1 open", out)


@pytest.mark.parametrize(
    ("phrase", "text", "hit"),
    [
        ("docs/old-route.md", "Read [the route](docs/old-route.md).", True),
        ("use the route", "Use [the route](docs/new.md) now", True),
        ("docs/old.md", "Use [the route](docs/new.md) now", False),
        ("rules[old][0]", "Read rules[old][0] now", True),
        ("--strict mode", "Run --strict mode", True),
        ("--strict mode", "--strict mode is on", True),
        ("--strict mode", "In restrict mode", False),
        ("must_retry_now", "call must_retry_now()", True),
        # A line can start with a mark that belongs to the word.
        ("use /autoplan first", "always use\n/autoplan first", True),
        ("use /autoplan first", "> always use\n> /autoplan first", True),
        ("run --strict mode", "always run\n--strict mode", True),
        ("issue #8504", "see issue\n#8504 for it", True),
        ("/ship", "- shipping is done by the bot", False),
        ("--strict", "- strict mode is gone", False),
        ("- the old rule", "It says the old rule.", True),
        ("first\n> - then /ship", "first then /ship", True),
        # `\\t` and `\\r` are escapes in a string and folders in a path.
        ("test-gate.ps1", "Run .\\scripts\\test-gate.ps1 now", True),
        ("scripts\\review.ps1", "Run .\\scripts\\review.ps1 now", True),
        ("don't wait", '{"a": "don\\u2019t wait"}', True),
        ("wait - then go", '{"a": "wait \\u2014 then go"}', True),
        ("a & b", "a &amp; b", True),
        ("my_name", "my\\_name", True),
        ("in ~/worktrees", "Put it in /worktrees", False),
        ("in /worktrees", "Put it in ~/worktrees", False),
        ("%HOME%\\.claude\\hooks", '{"p": "%HOME%\\\\.claude\\\\hooks"}', True),
        ("the pre-commit hook", "the pre-\n  commit hook", True),
        ("the \U0001f512 rule", '{"a": "the \\ud83d\\udd12 rule"}', True),
        ("&#" + "9" * 5000 + "; x", "nothing", False),
        ("hosted  workers\ngo", "hosted workers go", True),
        ("hosted workers", "hosted and local workers", False),
    ],
)
def test_a_phrase_with_marks_of_its_own(
    repo: Path, check: Check, phrase: str, text: str, *, hit: bool
) -> None:
    (repo / "doc.md").write_text(text, encoding="utf-8")
    code, out, _ = check(make_record(retired=[phrase]))
    expect_equal((code, "retired-text doc.md:1" in out), (1, True) if hit else (0, False))


@pytest.mark.parametrize(
    "data",
    [
        "Hosted workers go first".encode("utf-16"),
        "Hosted workers go first".encode("utf-16-le"),
        "Hosted workers go first".encode("utf-16-be"),
        "Hosted workers go first".encode("utf-8-sig"),
        "caf\u00e9: hosted workers go first".encode("latin-1"),
        b"\0hosted workers go first",
    ],
)
def test_a_phrase_is_found_in_each_encoding(repo: Path, check: Check, data: bytes) -> None:
    (repo / "blob.bin").write_bytes(data)
    code, out, _ = check(make_record())
    expect_equal(code, 1)
    expect_in("OPEN retired-text blob.bin:1", out)


def test_a_phrase_in_latin_1_letters_is_found(repo: Path, check: Check) -> None:
    (repo / "doc.md").write_bytes("Die \u00dcberpr\u00fcfung".encode("latin-1"))
    expect_equal(check(make_record(retired=["\u00fcberpr\u00fcfung"]))[0], 1)


def test_a_long_run_of_marks_does_not_stall_the_sweep(repo: Path, check: Check) -> None:
    noise = "hosted " + "> " * 40_000 + "_" * 40_000 + "[" * 40_000 + "](" * 40_000
    lines = "hosted\n" + "- \n" * 40_000 + " " * 40_000 + "+\n" * 40_000 + "\\" * 40_000
    text = noise + lines + "\nworkers go; first wait then\n"
    (repo / "doc.md").write_text(text, encoding="utf-8")
    start = time.monotonic()
    retired = ["hosted workers go first", "hosted - - workers go", "first - wait - then"]
    expect_equal(check(make_record(retired=retired))[0], 0)
    expect(time.monotonic() - start < LIMIT_SECONDS, "the search is slow")


def test_a_phrase_with_no_ascii_word_is_found(repo: Path, check: Check) -> None:
    (repo / "doc.md").write_text("Zuerst: \u00dcberpr\u00fcfung", encoding="utf-8")
    expect_equal(check(make_record(retired=["\u00fcberpr\u00fcfung"]))[0], 1)


def test_a_record_kept_in_the_repository_does_not_match_itself(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = repo / "change.json"
    path.write_text(json.dumps(make_record()), encoding="utf-8")
    expect_equal(change_record.main(["check", "--repo", str(repo), "--record", str(path)]), 0)
    capsys.readouterr()


def test_dated_history_is_kept_and_its_neighbor_is_not(repo: Path, check: Check) -> None:
    history = [{"path": "log.md", "marker": "2026-12-01"}]
    (repo / "log.md").write_text("- 2026-12-01: hosted workers go first\n", encoding="utf-8")
    expect_equal(check(make_record(history=history))[0], 0)
    with (repo / "log.md").open("a", encoding="utf-8") as handle:
        handle.write("- Now: hosted workers go first\n")
    code, out, _ = check(make_record(history=history))
    expect_equal(code, 1)
    expect_in("log.md:2", out)
    expect_not_in("log.md:1", out)


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("log.md", "- 2026-12-01: ruling\n- hosted workers go first\n"),
        ("log.md", "## 2026-12-01\nhosted workers go first\n"),
        ("log.md", "2026-12-01\n===\nhosted workers go first\n"),
        ("log.md", "| 2026-12-01 | old |\n| now | hosted workers go first |\n"),
        ("log.md", "> 2026-12-01: ruling\n>\n> hosted workers go first\n"),
        ("log.md", "> - 2026-12-01: ruling\n> - hosted workers go first\n"),
        ("log.md", "2026-12-01: hosted workers\n\ngo first\n"),
        ("log.md.tmpl", "- 2026-12-01: ruling\n- hosted workers go first\n"),
        ("log.py", "# 2026-12-01: ruling\nRULE = 'hosted workers go first'\n"),
        ("log.yaml", "was: 2026-12-01\nrule: hosted workers go first\n"),
    ],
)
def test_a_marker_excuses_only_its_own_block(
    repo: Path, check: Check, name: str, text: str
) -> None:
    (repo / name).write_text(text, encoding="utf-8")
    code, _, err = check(make_record(history=[{"path": name, "marker": "2026-12-01"}]))
    expect(code == 1, err)


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("log.md", "Until 2026-12-01 the rule was:\nhosted workers\ngo first.\n"),
        ("log.md", "> 2026-12-01: hosted workers\n> go first\n"),
        ("log.md.tmpl", "- 2026-12-01:\n  hosted workers go first\n"),
        ("log.md", "| 2026-12-01 | hosted workers go first |\n"),
        ("log.py", "RULE = 'local'  # 2026-12-01: hosted workers go first\n"),
    ],
)
def test_a_marker_excuses_the_whole_block(repo: Path, check: Check, name: str, text: str) -> None:
    (repo / name).write_text(text, encoding="utf-8")
    code, out, _ = check(make_record(history=[{"path": name, "marker": "2026-12-01"}]))
    expect(code == 0, out)


def test_an_excluded_hit_is_shown_but_not_open(repo: Path, check: Check) -> None:
    (repo / "tests").mkdir()
    (repo / "tests" / "a.md").write_text("hosted workers go first", encoding="utf-8")
    (repo / "tests-old.md").write_text("hosted workers go first", encoding="utf-8")
    code, out, _ = check(make_record(exclude=["tests/"]))
    expect_equal(code, 1)
    expect_in("EXCLUDED retired-text tests/a.md:1", out)
    expect_in("OPEN retired-text tests-old.md:1", out)


def test_a_file_in_an_old_windows_code_page_is_read(repo: Path, check: Check) -> None:
    (repo / "doc.md").write_bytes(b"We don\x92t wait.\n")
    code, out, _ = check(make_record(retired=["don't wait"]))
    expect_equal(code, 1)
    expect_in("OPEN retired-text doc.md:1: don't wait", out)


def test_an_escape_does_not_move_the_line_number(repo: Path, check: Check) -> None:
    text = '{"a": "x\\u000ay&#10;z"}\nHosted workers go first\n'
    (repo / "doc.json").write_text(text, encoding="utf-8")
    expect_in("doc.json:2: hosted", check(make_record())[1])


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("a.adoc", "* 2026-12-01 was x\n** Hosted workers go first\n"),
        ("a.adoc", ". 2026-12-01 was x\n.. Hosted workers go first\n"),
        ("a.md", "\u2022 2026-12-01 was x\n\u2022 Hosted workers go first\n"),
        ("a.md", "---\ndate: 2026-12-01\ndescription: Hosted workers go first\n---\nText.\n"),
        ("a.md", "Changed on 2026-12-01.\n> Hosted workers go first.\n"),
        ("a.md", "```yaml\nwas: 2026-12-01\nrule: hosted workers go first\n```\n"),
        ("a.md", "~~~yaml\nwas: 2026-12-01\nrule: hosted workers go first\n~~~\n"),
        ("a.md", f"````md\n{FENCED}````\n"),
        ("a.md", f"~~~md\n{FENCED}~~~\n"),
        ("a.md", f"1. ```sh\n   ls\n   ```\n\n{FENCED}"),
        ("a.md", f"```x``` is code.\n\n{FENCED}"),
        ("a.md", f"> ```\n> ls\n\n{FENCED}"),
        ("a.md", "a) 2026-12-01 was x\nb) Hosted workers go first\n"),
        ("a.md", "a <br\n/> b\n\n- 2026-12-01 was x\n- Hosted workers go first\n"),
    ],
)
def test_a_marker_excuses_no_other_item(repo: Path, check: Check, name: str, text: str) -> None:
    (repo / name).write_text(text, encoding="utf-8")
    record = make_record(history=[{"path": name, "marker": "2026-12-01"}])
    code, out, _ = check(record)
    expect_equal(code, 1)
    expect_in("1 open", out)


@pytest.mark.parametrize(
    "text",
    [
        "The owner said in issue\n#8504 on 2026-12-01 that\nhosted workers go first.\n",
        "On 2026-12-01 the `a|b` rule was:\nhosted workers go first.\n",
        "```sh\nls\n```\nOn 2026-12-01 the rule was:\nhosted workers go first.\n",
    ],
)
def test_a_marker_covers_each_line_of_its_paragraph(repo: Path, check: Check, text: str) -> None:
    (repo / "a.md").write_text(text, encoding="utf-8")
    expect_equal(check(make_record(history=[{"path": "a.md", "marker": "2026-12-01"}]))[0], 0)


def test_a_marker_must_stand_in_each_reading_of_an_unknown_encoding(
    repo: Path, check: Check
) -> None:
    marker = "2026-12-01 \u00e9t\u00e9"
    (repo / "a.md").write_bytes(f"{marker}: hosted workers go first".encode("cp1252"))
    expect_equal(check(make_record(history=[{"path": "a.md", "marker": marker}]))[0], 1)


@pytest.mark.parametrize(
    ("phrase", "text", "expected"),
    [
        ("limit is 30", "The limit is 300.", 0),
        ("limit is 30", "The limit is 30.", 1),
        ("limit is 0", "The limit is 0.45.", 0),
        ("limit is 30", "The limit is 30, not 40.", 1),
        ("30 workers", "Use 130 workers.", 0),
        ("5 workers", "Use 2.5 workers.", 0),
        ("ports 80", "Open ports 80,443.", 1),
        ("443 is open", "80,443 is open", 1),
        ("python 3.13", "Use Python 3.13.2.", 1),
        ("python 3", "Use Python 3.13.", 0),
        ("the route is https://x.test/old", "The route is <https://x.test/old>.", 1),
    ],
)
def test_a_phrase_keeps_its_number_and_reads_a_bare_link(
    repo: Path, check: Check, phrase: str, text: str, expected: int
) -> None:
    (repo / "a.md").write_text(text, encoding="utf-8")
    expect_equal(check(make_record(retired=[phrase]))[0], expected)


def test_a_marker_after_the_front_matter_covers_its_paragraph(repo: Path, check: Check) -> None:
    text = "---\nname: x\n---\nOn 2026-12-01 the rule was:\nHosted workers go first\n"
    (repo / "a.md").write_text(text, encoding="utf-8")
    record = make_record(history=[{"path": "a.md", "marker": "2026-12-01"}])
    expect_equal(check(record)[0], 0)


def test_many_hits_in_one_file_are_counted_fast(repo: Path, check: Check) -> None:
    (repo / "doc.md").write_text("hosted workers go first\n" * 40_000, encoding="utf-8")
    start = time.monotonic()
    code, out, _ = check(make_record())
    expect(time.monotonic() - start < LIMIT_SECONDS, "the search is slow")
    expect_equal(code, 1)
    expect_in("doc.md:40000: hosted", out)


def test_a_marker_for_one_file_excuses_no_other_file(repo: Path, check: Check) -> None:
    for name in ("a.md", "b.md"):
        (repo / name).write_text("2026-12-01: hosted workers go first.\n", encoding="utf-8")
    code, out, _ = check(make_record(history=[{"path": "a.md", "marker": "2026-12-01"}]))
    expect_equal(code, 1)
    expect_in("retired-text b.md:1", out)
    expect_not_in("a.md", out)
