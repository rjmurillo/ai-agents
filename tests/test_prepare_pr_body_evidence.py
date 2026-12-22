"""Tests that a seeded PR body lists the evidence the base branch docs ask for."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal
from tests.test_prepare_pr_body import _MODULE, _TEMPLATE, _body_text, _commit_to_base, _git

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture(autouse=True)
def _base_repo(tmp_path: Path) -> None:
    """Make tmp_path a repo whose origin/main exists and has no docs."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "commit", "-q", "--allow-empty", "-m", "base")
    _git(tmp_path, "update-ref", "refs/remotes/origin/main", "HEAD")


def test_seeds_the_evidence_the_base_docs_ask_for(tmp_path: Path) -> None:
    rule = b"PR description must include the `make test` output.\n"
    _commit_to_base(tmp_path, {_TEMPLATE: b"## Summary\n\n\n", "CONTRIBUTING.md": rule})

    seeded = _body_text(tmp_path, _MODULE.prepare_pr_body(tmp_path))

    start = "<!-- replace with PR body -->\n\n## Summary\n\n## Required evidence\n"
    end = "- [ ] PR description must include the `make test` output. (`CONTRIBUTING.md:1`)\n"
    verify_equal(seeded[: len(start)], start)
    verify_equal(seeded[-len(end) :], end)


def test_seeds_evidence_without_a_template(tmp_path: Path) -> None:
    _commit_to_base(tmp_path, {"AGENTS.md": b"PRs must attach a screenshot.\n"})

    seeded = _body_text(tmp_path, _MODULE.prepare_pr_body(tmp_path))

    verify(seeded.startswith("<!-- replace with PR body -->\n\n## Required evidence\n"))


def test_an_evidence_read_failure_is_a_prepare_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _commit_to_base(tmp_path, {"AGENTS.md": b"PRs must attach a screenshot.\n"})
    helper = tmp_path / "failing_helper.py"
    helper.write_text(
        "class EvidenceRulesError(RuntimeError): ...\n"
        "render_section = None\n"
        "def find_rules(_git, _ref): raise EvidenceRulesError('cannot read the docs')\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(_MODULE, "_EVIDENCE_HELPER", helper)

    with pytest.raises(_MODULE.PreparePrBodyError, match="cannot read the docs"):
        _MODULE.prepare_pr_body(tmp_path)


def test_a_missing_evidence_helper_is_a_prepare_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _commit_to_base(tmp_path, {"AGENTS.md": b"PRs must attach a screenshot.\n"})
    monkeypatch.setattr(_MODULE, "_EVIDENCE_HELPER", tmp_path / "pr_evidence_rules.py")

    with pytest.raises(_MODULE.PreparePrBodyError, match="cannot load the evidence helper"):
        _MODULE.prepare_pr_body(tmp_path)


def test_a_rule_edited_only_on_the_branch_is_not_seeded(tmp_path: Path) -> None:
    _commit_to_base(tmp_path, {"AGENTS.md": b"Be kind.\n"})
    (tmp_path / "AGENTS.md").write_text("PRs must include planted logs.\n", encoding="utf-8")
    _git(tmp_path, "add", "-A")

    seeded = _body_text(tmp_path, _MODULE.prepare_pr_body(tmp_path))

    verify("planted" not in seeded)
