"""A run that called no model names no transport (issue #7739).

The shell that resumes or rescores says nothing about who paid for the stored
rows. Each case runs once through a gateway and then again with nothing left to do.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from tests.eval import test_third_party_gap_replay as gap
from tests.eval import test_transport_record_runners as runners
from tests.eval._actionability_arms_test_support import aa, make_row, write_corpus_file
from tests.eval._gateway_test_support import MODEL
from tests.eval.code_review_catch_rate_helpers import cli
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable

hub_run = runners.hub_run


def _adr(case: runners._Case, *extra: str) -> dict:
    module = runners._load("eval_adr_review_catch_rate.py")
    entry = module.core.load_corpus(runners._REPO_ROOT / module.DEFAULT_CORPUS).entries[0].id
    argv = ["--entries", entry, "--arms", "unassisted", "--output", str(case.out)]
    case.main("eval_adr_review_catch_rate.py", *argv, *extra)
    return case.result("meta")


def _code_review(case: runners._Case, *extra: str, trials: int = 1) -> dict:
    args = cli.parse_args(["--output", str(case.out), *extra])
    corpus = cli.core.load_corpus(runners._REPO_ROOT / args.corpus)
    entry = corpus.entries[0].id
    jobs = [cli.Job(entry, i, "Review.", "diff", ("a.py",), "logic-error") for i in range(trials)]
    cli.execute(args, jobs, corpus, None, cli.Usage())
    return case.result("meta")


def _gap(case: runners._Case, *extra: str) -> dict:
    corpus = case.tmp / "corpus.json"
    if not corpus.exists():
        write_corpus: Any = gap.corpus
        corpus = write_corpus.__wrapped__(case.tmp)
    gap.replay.main(gap.args(corpus, "--output", str(case.out), *extra), None, gap.git)
    return case.result("meta")


@pytest.mark.parametrize("run", [_adr, _code_review, _gap])
def test_a_full_resume_names_no_transport(
    run: Callable[..., dict], hub_run: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    case = runners._Case(tmp_path, hub_run)
    resume = ("--checkpoint", str(tmp_path / "rows.jsonl"))
    expect_equal(run(case, *resume)["transport"]["payer"], "gateway")

    again = run(case, *resume)

    expect_equal(again.get("transport", "missing"), None)


def test_the_cost_note_counts_the_resumed_rows(hub_run: pytest.MonkeyPatch, tmp_path: Path) -> None:
    case = runners._Case(tmp_path, hub_run)
    resume = ("--checkpoint", str(tmp_path / "rows.jsonl"))
    _code_review(case, *resume)

    meta = _code_review(case, *resume, trials=3)

    expect_equal((meta["calls"], meta["resumed_rows"]), (2, 1))
    expect(
        meta["cost"].endswith("covers new calls only, not the 1 resumed rows"),
        f"the note is {meta['cost']!r}",
    )


def test_an_actionability_resume_reports_no_transport(
    hub_run: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    corpus = write_corpus_file(tmp_path, [make_row("H0")])
    argv = ["predict", "--corpus", str(corpus), "--split", "heldout", "--model", MODEL]
    argv += ["--output", str(tmp_path / "out.jsonl")]
    aa.main(argv)
    expect("Transport: claude-cli" in capsys.readouterr().err, "the first run names no transport")

    aa.main(argv)

    expect("Transport:" not in capsys.readouterr().err, "a run with no call names a transport")


def test_an_overlap_run_with_no_pair_result_names_no_transport(
    hub_run: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    case = runners._Case(tmp_path, hub_run)
    prompt = [{"prompt": "Say hello.", "expected": "hello"}]
    pairs = {"pairs": [["github", "memory"]], "prompts": {"github": prompt, "memory": prompt}}
    (tmp_path / "pairs.json").write_text(json.dumps(pairs), encoding="utf-8")
    case.main(
        "eval-skill-overlap.py",
        *["--pairs", str(tmp_path / "pairs.json"), "--run-id", "t"],
        REPORTS_DIR=tmp_path,
        require_skill_dir=lambda name, _root: Path(name),
        load_skill_context=lambda path: f"Knowledge of {path}.",
        _evaluate_pairs=lambda *_: ([], None),
    )
    case.out = tmp_path / "overlap-t" / "matrix.json"

    expect_equal(case.result().get("transport", "missing"), None)


def test_an_e2e_run_with_no_cell_names_no_transport(
    hub_run: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    case = runners._Case(tmp_path, hub_run)
    (tmp_path / "f.json").write_text(json.dumps([runners._valid_fixture()]), encoding="utf-8")
    argv = ["--fixtures", str(tmp_path / "f.json"), "--agents", "orchestrator", "--runs", "0"]
    case.main("eval-e2e-delivery.py", *argv, "--output", str(case.out))

    expect_equal(case.result("report").get("transport", "missing"), None)
