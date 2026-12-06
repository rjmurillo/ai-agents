"""Tests for the PR #7527 CodeRabbit minor findings that did not fit the review summary."""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

import adr_commits
import adr_docs
import adr_log
import adr_reason
import adr_scan
import adr_shape
import adr_write
import bootstrap_adr
import pytest
from adr_helpers import commit, git, new_repo, run_cli, write

from tests.step_meter import steps_in
from tests.step_mutants import mutant_of

if TYPE_CHECKING:
    from types import ModuleType

FENCE4, FENCE3 = "`" * 4, "`" * 3


def test_a_shorter_fence_inside_a_longer_one_does_not_close_it() -> None:
    log = f"## D-1 - One\n\n{FENCE4}\n{FENCE3}\n## D-17 - Example\n{FENCE4}\n\n## D-2 - Two\n"

    assert [entry.id for entry in adr_log.split_decision_log(log)] == ["D-1", "D-2"]


def test_the_first_valid_date_wins_over_an_invalid_earlier_one() -> None:
    assert adr_log.entry_date("date: 2026-02-30\ndate: 2026-03-01") == "2026-03-01"


def test_a_date_inside_a_fenced_example_is_not_metadata() -> None:
    assert adr_log.entry_date(f"Example:\n{FENCE3}\ndate: 2026-03-01\n{FENCE3}\n") is None


def test_an_id_field_without_a_space_is_not_the_title() -> None:
    body = "  Use pnpm everywhere for every package\n"

    tight = adr_log.split_decision_log(f"- id:D-001\n{body}")
    spaced = adr_log.split_decision_log(f"- id: D-001\n{body}")

    assert [e.title for e in tight] == [e.title for e in spaced]
    assert tight[0].title == "Use pnpm everywhere for every package"


def test_a_release_heading_at_the_start_of_a_policy_body_ends_it() -> None:
    assert adr_docs.section_body("changelog", "# 1.2.0\n\n- Added a thing") == ""


# "more text" is the last line of the body below and holds 9 characters. The whole body holds
# 200,013, so a rule search over the whole body reads about 22,000 times as much. The cap is 16,
# not 9, because the spy also records the short pattern strings the shipped function passes.
# A regex that reads more than 16 characters has read more than the last line.
_LAST_LINE_CHARS = 16
_RULE_FUNCTION = "_without_trailing_rule"
# The spy sees what a regex reads and no more. A Python loop over the blank run is seen by its
# steps: the shipped function is a handful of C calls, so it runs the same steps at 20,000 and at
# 200,000 blanks. The loop that the control adds scales with the run.
_RULE_BLANKS = (20_000, 200_000)
_FLAT_GROWTH = 1.5
_RULE_LOOP = '    head, newline, last = body.rstrip().rpartition("\\n")\n'
_RULE_LOOP_MUTANT = (
    '    for at in range(0, len(body), 5):\n        body.count("\\n", at)\n' + _RULE_LOOP
)


def _longest_text_re_reads(module: ModuleType, monkeypatch: pytest.MonkeyPatch, body: str) -> int:
    spy = MagicMock(wraps=re)  # records each call and passes it on to the real re
    monkeypatch.setattr(module, "re", spy)
    getattr(module, _RULE_FUNCTION)(body)
    texts = [arg for call in spy.method_calls for arg in call.args if isinstance(arg, str)]
    if not texts:
        pytest.fail("the function made no re call, so this check sees nothing")
    return max(len(text) for text in texts)


def _rule_steps(blanks: int) -> int:
    """Count the steps the rule check takes on a body with ``blanks`` blank lines.

    Returns:
        The bytecode instructions run in the module that holds the check.
    """
    body = "Text" + "\n" * blanks + "more"
    return steps_in(lambda: getattr(adr_docs, _RULE_FUNCTION)(body), Path(adr_docs.__file__).parent)


def _rule_step_problem() -> str:
    """Count the steps of the rule check at two blank-run widths.

    Returns:
        An empty string, or why the steps are zero or grow with the run.
    """
    small, large = (_rule_steps(blanks) for blanks in _RULE_BLANKS)
    if small < 1:
        return "the meter counted no steps: it sees nothing"
    if large > _FLAT_GROWTH * small:
        return f"{small} steps at {_RULE_BLANKS[0]} blanks, {large} at {_RULE_BLANKS[1]}"
    return ""


def test_a_trailing_rule_is_removed_and_blank_runs_stay_linear(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    body = "Text" + "\n" * 200_000 + "more text"

    longest = _longest_text_re_reads(adr_docs, monkeypatch, body)
    kept = adr_docs._without_trailing_rule(body)

    # No clock: the fix looks at the last line only, so the regex never reads the blank run.
    if longest > _LAST_LINE_CHARS:
        pytest.fail(
            f"a regex read {longest} characters of a body whose last line has 9, "
            f"over the {_LAST_LINE_CHARS} cap"
        )
    problem = _rule_step_problem()
    if problem:
        pytest.fail(f"a loop reads the blank run: {problem}")
    assert kept == body
    assert adr_docs._without_trailing_rule("Use semver.\n\n---") == "Use semver."
    assert adr_docs._without_trailing_rule("---") == "---"


def test_the_rule_step_bound_fails_when_a_loop_reads_the_blank_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative control: a loop over the blanks, with the same output and the same regex reads."""
    mutant = mutant_of(adr_docs, _RULE_FUNCTION, _RULE_LOOP, _RULE_LOOP_MUTANT)
    body = "Text" + "\n" * 50 + "more"
    if mutant(body) != getattr(adr_docs, _RULE_FUNCTION)(body):
        pytest.fail("the mutant changes the answer, not only the cost")
    monkeypatch.setattr(adr_docs, _RULE_FUNCTION, mutant)
    if not _rule_step_problem():
        pytest.fail("the step bound did not see a loop over the blank run")


def test_the_last_line_check_fails_when_the_rule_is_searched_from_every_newline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control: the same check, on the shipped module with its old regex form.

    The old clock (200,013 characters, under one second) took 181.6 seconds on this mutant on
    2026-12-04 and failed it, so the clock and this check both catch it.
    """
    shipped = (
        '    head, newline, last = body.rstrip().rpartition("\\n")\n'
        "    return head.rstrip() if newline and "
        're.fullmatch(r"-{3,}", last.rstrip(), _A) else body\n'
    )
    source = Path(adr_docs.__file__).read_text(encoding="utf-8")
    if source.count(shipped) != 1:
        pytest.fail("the function moved: point this control at it again")
    old_form = '    return re.sub(r"\\n+-{3,}\\s*\\Z", "", body, flags=_A)\n'
    mutant_file = tmp_path / "adr_docs_rule.py"
    mutant_file.write_text(source.replace(shipped, old_form), encoding="utf-8")
    spec = importlib.util.spec_from_file_location("adr_docs_rule", mutant_file)
    if spec is None or spec.loader is None:
        pytest.fail("the mutant module did not load")
    mutant = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mutant)
    # The mutant answers as the shipped module does on a body with a rule and on one without.
    rule = getattr(mutant, _RULE_FUNCTION)
    if rule("Use semver.\n\n---") != "Use semver.":
        pytest.fail("the mutant must still remove a trailing rule")
    if rule("Text\n\nmore text") != "Text\n\nmore text":
        pytest.fail("the mutant must keep a body with no rule")
    longest = _longest_text_re_reads(mutant, monkeypatch, "Text" + "\n" * 2000 + "more text")
    if longest <= _LAST_LINE_CHARS:
        pytest.fail(f"the check read {longest} characters and did not see the whole-body search")


def test_a_long_author_header_is_capped() -> None:
    raw = b"tree " + b"0" * 40 + b"\nauthor " + b"a" * 20_000 + b"\n\nAdopt Rust\n"

    record = adr_commits.parse_commit_object("1" * 40, raw)

    assert len(record.author) <= adr_commits.MAX_SUBJECT_CHARS


@pytest.mark.skipif(os.name == "nt", reason="a trailing space is not allowed in a Windows name")
def test_a_work_tree_path_that_ends_in_a_space_is_kept(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "r ")

    assert adr_scan.repo_root(repo) == repo


def test_a_missing_argument_prints_json_and_exits_two() -> None:
    code, payload = run_cli("locate")

    assert code == 2 and payload["error"] == "config" and "--repo" in payload["message"]


@pytest.mark.parametrize(("version", "refused"), [((2, 45, 0), True), ((2, 45, 1), False)])
def test_a_partial_clone_needs_a_git_that_honors_no_lazy_fetch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: tuple[int, ...], refused: bool
) -> None:
    repo = new_repo(tmp_path / "r")
    commit(repo, "Initial work")
    git(repo, "config", "extensions.partialClone", "origin")
    monkeypatch.setattr(bootstrap_adr, "_git_version", lambda _root: version)

    if refused:
        with pytest.raises(adr_scan.ConfigError, match="partial clone"):
            bootstrap_adr._refuse_lazy_fetch(repo)
    else:
        bootstrap_adr._refuse_lazy_fetch(repo)


def test_a_full_clone_is_never_refused_for_its_git_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = new_repo(tmp_path / "r")
    commit(repo, "Initial work")
    monkeypatch.setattr(bootstrap_adr, "_git_version", lambda _root: (2, 0, 0))

    bootstrap_adr._refuse_lazy_fetch(repo)


def test_a_work_tree_added_during_the_scan_still_refuses_the_out_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = new_repo(tmp_path / "r")
    commit(repo, "Initial work")
    linked = tmp_path / "linked"
    real_scan = adr_scan.scan

    def racing(*args: Any) -> dict[str, Any]:
        git(repo, "worktree", "add", "-q", str(linked))
        payload: dict[str, Any] = real_scan(*args)
        return payload

    monkeypatch.setattr(bootstrap_adr, "scan", racing)
    out = linked / "scan.json"

    assert bootstrap_adr.main(["scan", "--repo", str(repo), "--out", str(out)]) == 2
    assert not out.exists()


# Round 8 review findings

WHY = "Because the team already runs it in production and a second system needs a second on-call."
ORIGIN = "https://github.com/o/r"


def test_a_long_dotted_token_costs_linear_memory() -> None:
    start = time.perf_counter()
    existing = adr_docs.ExistingAdrs([("a.md", "a" + ".a" * 200_000)])

    # Clock kept: it guards the time of the id, hash, URL and number regexes on one long dotted
    # token. The memory guard is the ``ids`` size check, which stays. No count sees the time: 156
    # steps on a 400,001 character input, the cost is inside one regex call. No text check
    # replaces it: ``[\w.-]+`` and the other patterns have unbounded repeats or groups the check
    # refuses, and the constructor cuts no text first.
    # Mutant tried: ``_DOC_EXTENSION`` searched with a ``[\w.-]*`` prefix took 1049 seconds, so it
    # fails this clock.
    assert time.perf_counter() - start < 2.0 and len(existing.ids) <= 3


def test_a_filtered_covered_commit_still_hides_its_pull_request(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "r")
    write(repo, "docs/adr/0001-first.md", "# 1. First\n\n## Status\n\nAccepted\n")
    commit(repo, "Initial work")
    git(repo, "remote", "add", "origin", f"{ORIGIN}.git")
    squash = commit(repo, "feat: adopt Postgres for storage (#5)")
    write(repo, "docs/adr/0002-pg.md", f"# 2. Postgres\n\nFrom commit {squash}.\n")
    commit(repo, "docs: record the Postgres decision")
    row = {
        "number": 5,
        "title": "Adopt Postgres for storage",
        "body": WHY,
        "url": f"{ORIGIN}/pull/5",
        "merged_at": "2026-03-04T10:00:00Z",
        "author": {"login": "ada"},
    }

    payload = adr_scan.scan(repo, "HEAD", 300, None, [row])

    assert payload["candidates"] == [] and payload["dropped"]["already_documented"] == 1


def test_a_covered_commit_never_hands_over_another_prs_url() -> None:
    pr = adr_scan._Pending({"signals": [], "reason": "x"}, (), (f"{ORIGIN}/pull/9",), 9)
    source = {"url": f"{ORIGIN}/commit/{'a' * 40}"}
    covered = adr_scan._Pending(
        {"signals": [], "reason": None, "source": source},
        ("a" * 40,),
        (source["url"], f"{ORIGIN}/pull/3"),
        3,
    )

    adr_scan._absorb(pr, covered)

    assert f"{ORIGIN}/pull/3" not in pr.urls and source["url"] in pr.urls


def test_work_trees_falls_back_when_git_has_no_z(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = new_repo(tmp_path / "main")
    commit(repo, "Initial work")
    real = adr_scan.git_bytes

    def old_git(root: Path, *args: str, stdin: bytes | None = None) -> Any:
        if "-z" in args:
            return subprocess.CompletedProcess(args, 129, b"", b"error: unknown switch `z'")
        return real(root, *args, stdin=stdin)

    monkeypatch.setattr(adr_write, "git_bytes", old_git)

    assert adr_write.work_trees(repo) == [repo]


def test_an_id_field_drops_a_trailing_sentence_dot() -> None:
    entries = adr_log.split_decision_log(f"- id: D-7. Use Postgres\n  {WHY}\n")

    assert [entry.id for entry in entries] == ["D-7"]


def test_a_run_of_spaces_before_prose_is_rejected_quickly() -> None:
    start = time.perf_counter()
    found = adr_shape.FIXES_ONLY.search("Fixes #1" + " " * 50_000 + "x")

    # Clock kept: it guards backtracking in FIXES_ONLY on a long run of blanks before prose.
    # No count sees it: 0 steps on a 50,009 character input, the cost is inside one regex call.
    # No text check replaces it: the pattern has unbounded repeats and groups the check refuses,
    # and the test calls the pattern itself, so no cap cuts the text first.
    # Mutant tried: a doubled ``\s*`` before the final ``\Z`` took 38.7 seconds, so it fails this
    # clock.
    assert found is None and time.perf_counter() - start < 0.5


def test_a_pr_url_with_a_unicode_blank_is_incomplete() -> None:
    dropped: dict[str, int] = {}
    row = {
        "number": 5,
        "title": "Adopt Postgres for storage",
        "body": WHY,
        "url": f"{ORIGIN}/pull /5",
        "merged_at": "2026-03-04T10:00:00Z",
        "author": {"login": "ada"},
    }

    assert adr_commits.select_prs([row], dropped) == [] and dropped["pr_incomplete"] == 1


# Round 9 review findings


def test_an_abbreviated_out_flag_is_refused(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "r")
    commit(repo, "Initial work")
    out = tmp_path / "abbr.json"

    code, payload = run_cli("scan", "--repo", str(repo), "--ou", str(out))

    assert code == 2 and payload["error"] == "config" and not out.exists()


@pytest.mark.parametrize(
    ("version", "refused"),
    [((2, 39, 3), True), ((2, 39, 4), False), ((2, 44, 1), False), ((2, 45, 0), True)],
)
def test_a_promisor_remote_alone_marks_a_partial_clone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: tuple[int, int, int], refused: bool
) -> None:
    repo = new_repo(tmp_path / "r")
    commit(repo, "Initial work")
    git(repo, "config", "remote.origin.url", "https://example.invalid/o/r.git")
    git(repo, "config", "remote.origin.promisor", "true")
    monkeypatch.setattr(bootstrap_adr, "_git_version", lambda _root: version)

    if refused:
        with pytest.raises(adr_scan.ConfigError, match="partial clone"):
            bootstrap_adr._refuse_lazy_fetch(repo)
    else:
        bootstrap_adr._refuse_lazy_fetch(repo)


def test_a_promisor_set_to_false_is_not_a_partial_clone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = new_repo(tmp_path / "r")
    commit(repo, "Initial work")
    git(repo, "config", "remote.origin.promisor", "false")
    monkeypatch.setattr(bootstrap_adr, "_git_version", lambda _root: (2, 30, 0))

    bootstrap_adr._refuse_lazy_fetch(repo)


def test_a_long_author_name_keeps_its_date() -> None:
    name = b"a" * 4100
    raw = b"tree " + b"0" * 40 + b"\nauthor " + name + b" <a@b> 1700000000 +0000\n\nAdopt Rust\n"

    record = adr_commits.parse_commit_object("1" * 40, raw)

    assert (
        record.date.startswith("2023-11-14") and len(record.author) <= adr_commits.MAX_SUBJECT_CHARS
    )


def test_a_dotted_id_cited_as_a_file_name_is_named() -> None:
    existing = adr_docs.ExistingAdrs([("a.md", "See auth.session.md for the decision.")])

    # Only the document extension comes off: auth.session names neither auth nor D-1.
    assert existing.names_id("auth.session") and not existing.names_id("auth")


# Round 10 review findings

FOOTER = "BREAKING CHANGE: the old name is gone."


@pytest.mark.parametrize(
    ("body", "breaking"),
    [
        (f"Body.\n\n{FENCE3}old{FENCE3} is renamed to {FENCE3}new{FENCE3}.\n\n{FOOTER}", True),
        (f"Body.\n\n{FENCE4}\n{FENCE3}\n{FENCE4}\n\n{FOOTER}", True),
        (f"Body.\n\n{FENCE3}\nls\n{FENCE3}bash\nmore\n{FENCE3}\n\n{FOOTER}", True),
        (f"Body.\n\n{FENCE3}\nexample\n\n{FOOTER}", False),
        (f"Body.\n\n{FENCE3}\nBREAKING CHANGE: demo only\n{FENCE3}", False),
    ],
)
def test_a_closed_or_unclosed_fence_hides_a_breaking_footer(body: str, breaking: bool) -> None:
    assert adr_reason.breaking_change("feat: rename the field", body) is breaking


def test_a_bare_promisor_key_marks_a_partial_clone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = new_repo(tmp_path / "r")
    commit(repo, "Initial work")
    (repo / ".git" / "config").write_text(
        (repo / ".git" / "config").read_text(encoding="utf-8")
        + '[remote "origin"]\n\turl = https://example.invalid/o/r.git\n\tpromisor\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(bootstrap_adr, "_git_version", lambda _root: (2, 45, 0))

    with pytest.raises(adr_scan.ConfigError, match="partial clone"):
        bootstrap_adr._refuse_lazy_fetch(repo)


@pytest.mark.parametrize(
    "closing",
    [
        "See #12 for the details.",
        "PR #88 made this possible.",
        "Testing: ran the suite\nand it passed.",
    ],
)
def test_closing_prose_does_not_reach_back_to_an_earlier_breaking_line(closing: str) -> None:
    body = f"Body.\n\nBREAKING CHANGE: the old name is gone.\n\n{closing}"

    assert not adr_reason.breaking_change("feat: rename the field", body)


def test_a_trailer_paragraph_may_continue_a_value_on_an_indented_line() -> None:
    body = (
        "Body.\n\nBREAKING CHANGE: the old name is gone.\n\nRefs: #12\n  and #13\nSigned-off-by: a"
    )

    assert adr_reason.breaking_change("feat: rename the field", body)


# Round 11 review findings


@pytest.mark.parametrize("closing", ["Closes #12, #13", "Refs #12 #13", "Fixes #12"])
def test_a_footer_may_name_several_issues(closing: str) -> None:
    body = f"Body.\n\nBREAKING CHANGE: the old name is gone.\n\n{closing}"

    assert adr_reason.breaking_change("feat: rename the field", body)


@pytest.mark.parametrize("closing", ["Refs #12,#13", "Refs #12 #13 later"])
def test_an_issue_list_with_trailing_prose_is_not_a_footer(closing: str) -> None:
    body = f"Body.\n\nBREAKING CHANGE: the old name is gone.\n\n{closing}"

    assert not adr_reason.breaking_change("feat: rename the field", body)


def test_a_double_blank_line_does_not_hide_the_footer() -> None:
    body = "Body.\n\nBREAKING CHANGE: the old name is gone.\n\n\n\nSigned-off-by: a <a@b>"

    assert adr_reason.breaking_change("feat: rename the field", body)
