"""Which recorded eval files the citation gate skips, and which it still checks.

Every case holds a stale citation, so an exempt path passes and a policed one fails.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.validation.citation_freshness_helpers import GONE, _add_doc, _repo, _run

if TYPE_CHECKING:
    from pathlib import Path

EXEMPT = (0, "examined 0 citation(s)")
POLICED = (1, "not tracked at HEAD")


@pytest.mark.parametrize(
    ("path", "outcome"),
    [
        # A Cradle scenario quotes an issue with the lines of its own old base commit.
        (".project-toolkit/factory/cradle/scenarios/issue-7037-example.json", EXEMPT),
        (".project-toolkit/factory/cradle/scenarios/nested/issue.json", POLICED),
        (".project-toolkit/factory/cradle/registrations/run.json", POLICED),
        # The record of a loop proof run quotes files of its own throwaway repository.
        (".project-toolkit/factory/improvement-loop/proof/pilots/noise-1.json", EXEMPT),
        (".project-toolkit/factory/improvement-loop/proof/runs/6c628eb1043e/noise-1.json", EXEMPT),
        (".project-toolkit/factory/improvement-loop/proof/runs/nested/noise-1.json", POLICED),
        (".project-toolkit/factory/improvement-loop/proof/runs/noise-1.json", POLICED),
        (".project-toolkit/factory/improvement-loop/proof/README.md", POLICED),
        # Issue #5768: raw replies in a live run report quote invented paths.
        ("evals/durable-outcome-live/run-1/cont-a/report.json", EXEMPT),
        # Issue #8325: a scored row copies the model's finding text, which can
        # cite a file of the reviewed diff that this tree never had.
        ("evals/adr-review-catch-rate/results/2026-12-26-some-model.json", EXEMPT),
        ("evals/code-review-catch-rate/results/2026-12-26-some-model.json", EXEMPT),
        # Authored files beside a run record, dated or not, stay policed.
        ("evals/code-review-catch-rate/results/2026-12-26-some-model.md", POLICED),
        ("evals/code-review-catch-rate/results/notes.json", POLICED),
        ("evals/code-review-catch-rate/results/sub/2026-12-26-some-model.json", POLICED),
        ("evals/code-review-catch-rate/corpus.json", POLICED),
        ("evals/third-party-review-gap/results/2026-12-26-some-model.json", POLICED),
    ],
)
def test_only_recorded_runs_are_exempt(
    path: str, outcome: tuple[int, str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _repo(tmp_path)
    _add_doc(root, path, f'{{"text": "See {GONE}:1 for details."}}\n')

    code, out = _run(root, capsys)

    assert (code, outcome[1] in out) == (outcome[0], True), out
