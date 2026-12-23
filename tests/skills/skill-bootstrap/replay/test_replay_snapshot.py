"""Historical review context must never depend on a future fix or the checkout."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import replay_mine as mine
import replay_snapshot as snapshot
import replay_split as split

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

from .replay_helpers import commit, git, new_repo

if TYPE_CHECKING:
    from pathlib import Path


def test_original_fix_subject_is_allowed_only_in_historical_data() -> None:
    subject = "handle a missing record"
    expected = {"fix_sha": "a" * 40, "fix_subject": subject, "defect_summary": "index error"}
    case = {"expected_finding": expected}
    verify_equal(split.leak_reasons(subject, case, "", subject), [])
    repeated = split.leak_reasons(subject + "\n" + subject, case, "", subject, guidance=subject)
    verify_equal(repeated, ["fix subject"])


@pytest.mark.parametrize("nested", [True, False])
def test_snapshot_uses_external_temp_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, nested: bool
) -> None:
    repo = new_repo(tmp_path / "live")
    intro = commit(repo, {"a.py": "x = 1"}, "introduce")
    scratch = (repo if nested else tmp_path) / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(snapshot.tempfile, "gettempdir", lambda: str(scratch))
    original = snapshot.verify_checkout

    def check(source: Path, checkout: Path, sha: str) -> None:
        verify_equal(checkout.parent, tmp_path if nested else scratch)
        original(source, checkout, sha)

    monkeypatch.setattr(snapshot, "verify_checkout", check)
    verify("x = 1" in snapshot.source_context(repo, {"sha": intro, "files_reviewed": ["a.py"]}))


def test_context_reads_only_the_introducer_and_leaves_source_untouched(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "live")
    intro = commit(repo, {"a.py": "original = 7\n"}, "introduce")
    fix = commit(repo, {"a.py": "corrected = 8\n"}, "fix")
    (repo / "a.py").write_text("dirty = 9\n", encoding="utf-8")
    context = snapshot.source_context(repo, {"sha": intro, "files_reviewed": ["a.py"]})
    verify("original = 7" in context)
    verify("corrected" not in context)
    verify("dirty" not in context)
    verify_equal(git(repo, "rev-parse", "HEAD").strip(), fix)
    verify_equal((repo / "a.py").read_text(encoding="utf-8"), "dirty = 9\n")
    verify_equal(list(tmp_path.iterdir()), [repo])


def test_guard_rejects_the_live_checkout_even_at_introducer(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "live")
    intro = git(repo, "rev-parse", "HEAD").strip()
    with pytest.raises(mine.ConfigError):
        snapshot.verify_checkout(repo, repo, intro)
    with pytest.raises(mine.ConfigError):
        snapshot.verify_checkout(tmp_path / "elsewhere", repo, intro)


def test_prompt_digest_binds_both_messages_and_ignores_arm_label() -> None:
    prompt = {"condition": "baseline", "system": "review", "user": "diff"}
    digest = snapshot.prompt_digest(prompt)
    verify_equal(snapshot.prompt_digest(dict(prompt, condition="null_control")), digest)
    verify(snapshot.prompt_digest(dict(prompt, system="other")) != digest)
    verify(snapshot.prompt_digest(dict(prompt, user="other")) != digest)


@pytest.mark.parametrize("model", [None, "other", ""])
def test_verify_rows_refuses_unknown_or_mixed_models(model: str | None) -> None:
    row = {"condition": "baseline", "case_id": "C", "prompt_sha256": "digest", "model": "first"}
    with pytest.raises(mine.ConfigError, match="one reviewer model"):
        snapshot.verify_rows(
            [row, dict(row, model=model)], {("C", "baseline"): "digest"}, "baseline"
        )


def test_null_must_repeat_incumbent_on_updates() -> None:
    row = {
        "condition": "null_control",
        "case_id": "C",
        "prompt_sha256": "base",
        "model": "reviewer",
    }
    expected = {("C", "baseline"): "base", ("C", "current_skill"): "old"}
    with pytest.raises(mine.ConfigError, match="digest mismatch"):
        snapshot.verify_rows([row], expected, "current_skill")
    snapshot.verify_rows([dict(row, prompt_sha256="old")], expected, "current_skill")


def test_unavailable_context_is_not_a_diff_only_fallback(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "live")
    intro = commit(repo, {"binary.dat": "a\0b"}, "binary only")
    with pytest.raises(mine.ConfigError, match="no reviewable source"):
        snapshot.source_context(repo, {"sha": intro, "files_reviewed": ["binary.dat"]})


def test_verify_rows_refuses_model_switch_behind_alias() -> None:
    row = {"condition": "baseline", "case_id": "C", "prompt_sha256": "digest", "model": "alias"}
    with pytest.raises(mine.ConfigError, match="one served model"):
        snapshot.verify_rows(
            [dict(row, served_model=actual) for actual in ("v1", "v2")],
            {("C", "baseline"): "digest"},
            "baseline",
        )


def test_check_identity_checks_plain_rows_only_when_one_names_provenance() -> None:
    legacy = {"condition": "baseline", "case_id": "C"}
    snapshot.check_identity([legacy, legacy], "x", strict=False)
    with pytest.raises(mine.ConfigError, match="one reviewer model"):
        snapshot.check_identity([legacy], "x", strict=True)
    mixed = [dict(legacy, model="a"), dict(legacy, model="b")]
    with pytest.raises(mine.ConfigError, match="one reviewer model"):
        snapshot.check_identity(mixed, "x", strict=False)


@pytest.mark.parametrize("field", ["served_model", "prompt_sha256"])
def test_a_row_cannot_skip_the_identity_check_by_dropping_its_model(field: str) -> None:
    rows = [{"model": "a", "served_model": "v1"}, {field: "v2"}]
    with pytest.raises(mine.ConfigError, match="one reviewer model"):
        snapshot.check_identity(rows, "x", strict=False)


def test_an_error_row_without_a_served_model_does_not_fail_plain_scoring() -> None:
    rows = [
        {"model": "alias", "served_model": "alias-2026"},
        {"model": "alias", "error": "timeout"},
        {"model": "alias", "served_model": "alias-2026"},
    ]
    snapshot.check_identity(rows, "x", strict=False)
    with pytest.raises(mine.ConfigError, match="one served model"):
        snapshot.check_identity(
            [*rows, {"model": "alias", "served_model": "other"}], "x", strict=False
        )
    with pytest.raises(mine.ConfigError, match="one served model"):
        snapshot.check_identity(rows, "x", strict=True)


def test_a_summary_the_baseline_already_shows_is_no_leak_but_a_new_one_is() -> None:
    case = {"expected_finding": {"fix_sha": "a" * 40, "fix_subject": "", "defect_summary": "wrong"}}
    base = "find wrong output"
    verify_equal(split.leak_reasons(base, case, "", base), [])
    verify_equal(split.leak_reasons(base, case, "", ""), ["defect summary"])
    prompt = base + "\nskill says wrong"
    verify_equal(split.leak_reasons(prompt, case, "", "nothing"), ["defect summary"])
    quoted = split.leak_reasons(prompt, case, "", base, guidance="skill says wrong")
    verify_equal(quoted, ["defect summary"])
