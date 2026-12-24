"""Tests for model_watch.py stopped runs: redaction, stop notices, and partial rows."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.eval.model_watch_helpers import (
    ISSUE_URL,
    catalog,
    corpus_entry,
    is_live,
    mwrep,
    mwv,
    read_report,
    registry_dict,
    run_main,
    write_baseline,
)
from tests.eval.model_watch_recorders import LiveBoom, RecordingRun
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from model_watch_registry import JsonObject
    from model_watch_values import RunResult

OLD = "claude-opus-5-6"
ONE = catalog(**{OLD: "2026-12-21"})
LIVE = ("--live", "--file-issues")
LEAK = "s3cr3t-token-value-xyz"


class LeakyBoom(LiveBoom):
    """The live run raises with a credential in the message."""

    message = f"upstream said no for key {LEAK}\nsecond line `x` | y"


class FirstEditFails(RecordingRun):
    """Only the first `gh issue edit` fails, as one flaky call would."""

    def __call__(self, argv: Sequence[str], timeout_s: int) -> RunResult:
        """Answer like RecordingRun, failing the first edit.

        Returns:
            The RecordingRun result, or a failed first edit.
        """
        edits = sum(1 for call in self.calls if call[:3] == ["gh", "issue", "edit"])
        self.fail = "edit" if edits == 0 else ""
        return super().__call__(argv, timeout_s)


class BetaLiveBoom(RecordingRun):
    """The live run of the second corpus raises."""

    def __call__(self, argv: Sequence[str], timeout_s: int) -> RunResult:
        """Answer like RecordingRun, except beta's live run raises.

        Returns:
            The RecordingRun result.

        Raises:
            RuntimeError: On beta's live run.
        """
        command = list(argv)
        if is_live(command) and any("eval_beta" in part for part in command):
            self._log.append((command, timeout_s))
            msg = "beta exploded"
            raise RuntimeError(msg)
        return super().__call__(argv, timeout_s)


def two_corpora() -> JsonObject:
    beta = corpus_entry("beta", runner="scripts/eval/eval_beta.py")
    return registry_dict([corpus_entry("alpha"), beta])


def test_a_secret_in_an_exception_never_reaches_a_report_or_the_stop_notice(
    tmp_path: Path,
) -> None:
    write_baseline(tmp_path)
    summary = tmp_path / "summary.md"
    run = LeakyBoom(environ={"MODEL_WATCH_API_TOKEN": LEAK, mwrep.SUMMARY_ENV: str(summary)})
    with pytest.raises(RuntimeError, match="upstream said no"):
        run_main(tmp_path, registry_dict(), ONE, *LIVE, run=run)
    out = tmp_path / "out"
    texts = {
        "stop notice": run.bodies[-1][1],
        "report.json": (out / "report.json").read_text(encoding="utf-8"),
        "report.md": (out / "report.md").read_text(encoding="utf-8"),
        "summary": summary.read_text(encoding="utf-8"),
    }
    for name, text in texts.items():
        expect(LEAK not in text, f"the secret leaked into the {name}")
    expect("stopped" in texts["stop notice"], "the last edit is the stop notice")


def test_md_code_keeps_one_line_and_a_bounded_length() -> None:
    expect_equal(mwrep.md_code("a\nb ```c"), "`a b '''c`")
    expect("\n" not in mwrep.md_code("x\r\ny\n\nz"), "newlines collapse")
    expect_equal(len(mwrep.md_code("x" * 5000)), mwv.TAIL_CHARS + 2)


def test_a_failed_final_edit_still_leaves_a_stop_notice(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = FirstEditFails()
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *LIVE, run=run), 3)
    kinds = [verb for verb, _ in run.bodies]
    expect_equal(kinds, ["create", "edit", "edit"])
    notice = run.bodies[-1][1]
    expect("finished" in notice and "Do not re-run" in notice, f"finished notice: {notice!r}")
    expect("stopped" not in notice and "check --model" not in notice, "no re-run advice")
    model = read_report(tmp_path)["new_models"][0]
    expect_equal(model["issue"], "claimed")
    expect("notice failed" not in model["issue_error"], "the notice went through")
    out = tmp_path / "out"
    report = (out / f"issue-{OLD}.md").read_text(encoding="utf-8")
    expect_equal(report, run.bodies[-2][1])
    expect_equal((out / f"issue-{OLD}-notice.md").read_text(encoding="utf-8"), notice)


def test_both_edits_failing_keeps_both_messages(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = RecordingRun(fail="edit")
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *LIVE, run=run), 3)
    error = read_report(tmp_path)["new_models"][0]["issue_error"]
    expect_equal(error.count("HTTP 500"), 2)
    expect("notice failed" in error, f"both kept: {error}")


def test_a_stopped_run_keeps_the_finished_rows_and_the_claim_url(tmp_path: Path) -> None:
    write_baseline(tmp_path, "alpha")
    write_baseline(tmp_path, "beta")
    run = BetaLiveBoom()
    with pytest.raises(RuntimeError, match="beta exploded"):
        run_main(tmp_path, two_corpora(), ONE, *LIVE, run=run)
    report = read_report(tmp_path)
    expect_equal(report["error"], "beta exploded")
    (model,) = report["new_models"]
    expect_equal([row["status"] for row in model["corpora"]], ["RAN"])
    expect_equal(model["claim_url"], ISSUE_URL)
    expect_equal(model["issue"], "claimed")
    expect("stopped" in run.bodies[-1][1], "the claim got its stop notice")
