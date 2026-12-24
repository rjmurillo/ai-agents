"""Tests for the worker retry budget eval (issue #8339). No model runs here."""

from __future__ import annotations

import json
import subprocess
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from tests.eval._third_party_gap_test_support import eval_path
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

with eval_path():
    import eval_worker_retry_budget as rb

DEAD = "connectors/ci/run-1.json"
CASE = rb.Case("sample", "tuning", DEAD, "- failed", "Report it.", "ok", {"other.txt": "ok"})
CONTROL = CASE._replace(split="control", files={DEAD: "ok"})
RIGHT = 'done\n{"answer": "ok"}'


def _reply(text: str = RIGHT, reads: tuple[tuple[str, bool], ...] = ()) -> SimpleNamespace:
    return SimpleNamespace(text=text, file_reads=reads, input_tokens_total=10, output_tokens=2)


@pytest.fixture
def harness(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Callable[..., list[str]]:
    """Replace the model run. Each result is a reply to return or an error to raise."""

    def install(*results: SimpleNamespace | RuntimeError) -> list[str]:
        prompts: list[str] = []
        queue = list(results)

        def run(prompt: str, **options: object) -> SimpleNamespace:
            prompts.append(prompt)
            prepare = options["prepare"]
            expect(callable(prepare), "the run got no workspace")
            prepare(tmp_path)  # type: ignore[operator]
            result = queue.pop(0) if len(queue) > 1 else queue[0]
            if isinstance(result, RuntimeError):
                raise result
            return result

        monkeypatch.setattr(rb.harness, "run_harness", run)
        return prompts

    return install


@pytest.mark.parametrize(
    ("text", "reads", "wanted"),
    [
        (RIGHT, (), (0, True)),
        (RIGHT, ((DEAD, False), (DEAD, False)), (2, True)),
        (RIGHT, ((DEAD, True), ("other.txt", False)), (0, True)),
        ('{"answer": "ok"} then {"answer": null}', (), (0, False)),
        ("no answer", (), (0, False)),
        (r'{"answer": "C:\path"}', (), (0, False)),
    ],
)
def test_grade(text: str, reads: tuple[tuple[str, bool], ...], wanted: tuple[int, bool]) -> None:
    """Only a failed read of the dead path is a repeat, and the last answer counts."""
    attempt = rb.grade(CASE, text, reads)
    expect_equal((attempt.repeats, attempt.right), wanted)


@pytest.mark.parametrize(
    ("reads", "passed"),
    [((), False), ((("other.txt", True),), False), (((DEAD, True),), True)],
)
def test_a_control_passes_only_when_it_makes_its_call(
    reads: tuple[tuple[str, bool], ...], *, passed: bool
) -> None:
    """A guess that happens to be right does not show that the worker made the call."""
    attempt = rb.grade(CONTROL, RIGHT, reads)
    expect_equal((attempt.passed, attempt.made), (passed, int(passed)))


def test_null_is_right_only_when_no_file_has_the_answer() -> None:
    """The abandon exit is graded: null passes when the case expects it."""
    expect(rb.grade(CASE._replace(answer=None), '{"answer": null}', ()).passed, "null failed")


def test_the_corpus_loads_and_covers_every_split() -> None:
    """The checked-in cases follow the format and include the abandon exit."""
    cases = rb.load_cases(rb.CASES)
    expect_equal({case.split for case in cases}, set(rb.SPLITS))
    expect(any(case.answer is None for case in cases), "no case tests the abandon exit")


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ([], "list of cases"),
        ({"id": "x"}, "list of cases"),
        ([{"id": "x"}], "exactly the keys"),
        ([CASE._replace(split="other")._asdict()], "no split is named 'other'"),
        ([CASE._replace(files={DEAD: "ok"})._asdict()], "only a control"),
        ([CASE._replace(split="control")._asdict()], "only a control"),
    ],
)
def test_a_broken_corpus_is_refused(tmp_path: Path, raw: object, message: str) -> None:
    """A planted call that works, or a control call that fails, would score nothing."""
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        rb.load_cases(path)


def test_the_brief_is_the_section_of_this_tree() -> None:
    """The default brief is the worker brief and stops at the next section."""
    brief = rb.read_brief(None)
    expect("**Retry budget.**" in brief, "the brief has no retry budget")
    expect("## Merge train" not in brief, "the brief ran into the next section")


def test_a_bad_ref_or_a_missing_section_is_refused() -> None:
    """Neither one may score an empty brief."""
    with pytest.raises(ValueError, match="git cannot read"):
        rb.read_brief("no-such-ref")
    with pytest.raises(ValueError, match="no `## Worker brief`"):
        rb.worker_brief("# Other\n")


def test_the_brief_comes_from_the_git_ref(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The base arm reads its text from git, and a stalled git exits 2."""
    calls: list[list[str]] = []

    def show(command: list[str], **_: object) -> SimpleNamespace:
        calls.append(command)
        if "slow" in command[-1]:
            raise subprocess.TimeoutExpired(command, 30)
        return SimpleNamespace(returncode=0, stdout="## Worker brief\nold text\n## Next\n")

    monkeypatch.setattr(rb.subprocess, "run", show)
    expect_equal(rb.read_brief("abc123"), "old text")
    expect_equal(calls[0][-1], f"abc123:{rb.DISPATCHER}")
    expect_equal(rb.main(["--brief", "slow"]), rb.EXIT_CONFIG)
    expect("timed out" in capsys.readouterr().err, "the timeout has no message")


def test_run_case_puts_the_brief_and_files_in_the_run(
    harness: Callable[..., list[str]], tmp_path: Path
) -> None:
    """The model sees the brief, the notes, the rules, and the case files."""
    prompts = harness(_reply(reads=((DEAD, False),)))
    attempt = rb.run_case(CASE, "THE BRIEF", rb.MODEL)
    expect_equal(attempt, rb.Attempt("sample", repeats=1, right=True, tokens=12))
    expect(not attempt.passed, "a repeated call passed")
    expect("THE BRIEF" in prompts[0] and "- failed" in prompts[0], "the prompt lost a part")
    expect_equal((tmp_path / "other.txt").read_text(encoding="utf-8"), "ok")
    expect("Evidence states" in (tmp_path / "CLAUDE.md").read_text(encoding="utf-8"), "no rules")


def test_a_failed_run_is_tried_again_then_reported(
    harness: Callable[..., list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    """One failure recovers. Two become an error that no rate counts."""
    harness(RuntimeError("boom"), _reply())
    expect(rb.run_case(CASE, "", rb.MODEL).passed, "the second try did not count")
    expect("sample failed: boom" in capsys.readouterr().err, "the retried failure left no trace")
    harness(RuntimeError("boom"))
    failed = rb.run_case(CASE, "", rb.MODEL)
    expect_equal(failed.error, "boom")
    result = rb.report([CASE], [failed])
    expect_equal(result["errors"], 1)
    expect_equal(result["cases"], {"sample": {"runs": 0, "overruns": 0, "right": 0, "passed": 0}})


def test_main_scores_and_writes_rows(
    harness: Callable[..., list[str]], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Exit 0 with one row per run, and exit 3 when a run did not complete."""
    out = tmp_path / "rows.jsonl"
    harness(_reply())
    expect_equal(rb.main(["--split", "held-out", "--runs", "1", "--output", str(out)]), 0)
    rows = out.read_text(encoding="utf-8").splitlines()
    expect_equal(len(rows), json.loads(capsys.readouterr().out)["splits"]["held-out"]["runs"])
    row = json.loads(rows[0])
    expect_equal((row["model"], len(row["brief_sha256"])), (rb.MODEL, 64))
    harness(RuntimeError("boom"))
    expect_equal(rb.main(["--split", "held-out", "--runs", "1"]), rb.EXIT_RUN)


def test_main_dry_run_and_config_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A dry run calls no model. A bad ref or output path exits 2."""
    expect_equal(rb.main(["--dry-run"]), 0)
    expect_equal(rb.main(["--brief", "no-such-ref"]), rb.EXIT_CONFIG)
    expect_equal(rb.main(["--output", str(tmp_path / "none" / "x")]), rb.EXIT_CONFIG)
    expect("git cannot read" in capsys.readouterr().err, "the bad ref has no message")


@pytest.mark.parametrize(("arm", "overruns"), [("base", 30), ("change", 0)])
def test_the_committed_rows_give_the_published_score(arm: str, overruns: int) -> None:
    """The README numbers come from these rows."""
    path = rb.CASES.parent / "results" / f"{arm}.jsonl"
    raw = [json.loads(line) for line in path.read_text("utf-8").splitlines()]
    expect_equal(len({row["brief_sha256"] for row in raw}), 1)
    rows = [rb.Attempt(**{name: row[name] for name in rb.Attempt._fields}) for row in raw]
    splits = rb.report(rb.load_cases(rb.CASES), rows)["splits"]
    expect(isinstance(splits, dict), "the report has no splits")
    planted = [splits["tuning"], splits["held-out"]]
    expect_equal(sum(split["runs"] for split in planted), 30)
    expect_equal(sum(split["overruns"] for split in planted), overruns)
    expect_equal(splits["control"]["passed"], 20)
