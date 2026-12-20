"""Historical review context must never depend on a future fix or the checkout."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import replay_mine as mine
import replay_snapshot as snapshot

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

from .replay_helpers import commit, git, new_repo

if TYPE_CHECKING:
    from pathlib import Path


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
