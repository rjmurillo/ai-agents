"""Tests for SkillForge validate-skill.py structural validator.

Covers P0 remediation items from critique review (issue #1380):
- P0-2: Description word count validation
- P0-3: Trigger phrase character validation (CWE-94)
- P0-2 (threshold): Trigger count range alignment (1-5 not 3-5)
"""

# taste-lint: ignore file-size - structural regression cases intentionally stay
# co-located to share dynamic import setup and catch collection-order interactions.

from __future__ import annotations

import importlib.util
import os
import sys
import types
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

import pytest

if TYPE_CHECKING:
    from types import ModuleType

_scripts_dir = os.path.join(
    os.path.dirname(__file__),
    "..",
    ".claude",
    "skills",
    "skillforge",
    "scripts",
)


def _load_validator_module() -> ModuleType:
    """Import validate-skill.py from its hyphenated filename.

    The import puts the scripts directory on sys.path and caches ``_path_guard``.
    Both are undone on exit, so other test files that load their own copy of the
    skillforge scripts resolve their own sibling ``_path_guard`` (#8050). The real
    ``_constants`` stays cached, as it did before, and so do the modules the
    validator imports at load time (``_yaml_scalars``, ``hook_utilities``).

    Returns:
        The imported validator module.
    """
    saved_path = list(sys.path)
    saved_guard = sys.modules.pop("_path_guard", None)
    try:
        spec = importlib.util.spec_from_file_location(
            "validate_skill",
            os.path.join(os.path.abspath(_scripts_dir), "validate-skill.py"),
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        # The validator imports ``_constants`` when a check runs, with hardcoded
        # fallbacks that lack newer keys such as ``model-rationale``. Cache the
        # real module now, while the scripts directory is still on sys.path.
        importlib.import_module("_constants")
    finally:
        sys.path[:] = saved_path
        sys.modules.pop("_path_guard", None)
        if saved_guard is not None:
            sys.modules["_path_guard"] = saved_guard
    return module


SkillValidator = _load_validator_module().SkillValidator


class _ValidatorLike(Protocol):
    """Structural view of SkillValidator used by this test suite.

    The validator is imported via importlib from a hyphenated filename, so its
    static type is ``Any``. Returning this Protocol from ``_make_skill`` keeps
    the test bodies type-checked against a fixed surface instead of ``Any``.
    """

    errors: list[str]

    def load_skill(self) -> bool: ...

    def parse_frontmatter(self) -> bool: ...

    def validate_frontmatter(self) -> None: ...

    def validate_triggers(self) -> None: ...


def _make_skill(tmp_path: Path, content: str) -> _ValidatorLike:
    """Create a skill directory with SKILL.md and return a validator."""
    skill_dir = tmp_path / "test-skill"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(content, encoding="utf-8")
    # Change to tmp_path so CWE-22 path check passes
    orig = os.getcwd()
    os.chdir(tmp_path)
    try:
        validator: _ValidatorLike = SkillValidator(str(skill_dir))
    finally:
        os.chdir(orig)
    return validator


def _scrub_scripts_dir_from_sys_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """Drop the skillforge scripts directory from sys.path for the test.

    Other test files insert it at import time and never remove it, which would hide
    what a load of the validator leaves behind or removes.
    """
    scripts = Path(_scripts_dir).resolve()
    monkeypatch.setattr(sys, "path", [p for p in sys.path if Path(p).resolve() != scripts])


@pytest.mark.parametrize("cached", [None, types.ModuleType("_path_guard")], ids=["none", "earlier"])
def test_loading_the_validator_leaves_import_state_as_found(
    monkeypatch: pytest.MonkeyPatch, cached: types.ModuleType | None
) -> None:
    """The load must not leave the scripts directory on sys.path or a cached _path_guard.

    validate-skill.py puts its own directory on sys.path when it cannot find the
    sibling _path_guard. A copy left there, or a cached _path_guard, makes the
    skillforge guard tests in other files import the .claude copy for every plugin
    tree. That showed only when one pytest process ran all three files (#8050).
    ``cached`` is the ``_path_guard`` that an earlier test left: none, or one the load
    must put back.
    """
    _scrub_scripts_dir_from_sys_path(monkeypatch)
    if cached is None:
        monkeypatch.delitem(sys.modules, "_path_guard", raising=False)
    else:
        monkeypatch.setitem(sys.modules, "_path_guard", cached)
    before = list(sys.path)
    try:
        _load_validator_module()
        if sys.path != before:
            pytest.fail(f"sys.path changed by the load: {sys.path[:1]} first, was {before[:1]}")
        if sys.modules.get("_path_guard") is not cached:
            pytest.fail("the load left a different _path_guard in sys.modules")
    finally:
        if cached is None:
            sys.modules.pop("_path_guard", None)


def test_the_validator_reads_the_real_constants_after_the_load(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A ``model-rationale`` key (ADR-080) is allowed, so ``_constants`` is the real module.

    The hardcoded fallback in validate-skill.py predates that key and reports it as an
    unexpected property, so a restored sys.path that hides ``_constants`` fails here.
    The test loads a fresh validator with ``_constants`` evicted, so the result does
    not depend on which other test file cached ``_constants`` first.
    """
    _scrub_scripts_dir_from_sys_path(monkeypatch)
    monkeypatch.delitem(sys.modules, "_constants", raising=False)
    monkeypatch.setitem(globals(), "SkillValidator", _load_validator_module().SkillValidator)
    content = (
        "---\nname: test-skill\n"
        "description: This is a valid description with enough words\n"
        "model-rationale: a bare cost-tier alias pin needs one\n"
        "---\n# Title\n## Triggers\n`one` `two` `three`\n"
        "## Process\nSteps.\n## Verification\n- [ ] a\n- [ ] b\n"
    )
    v = _make_skill(tmp_path, content)
    v.load_skill()
    v.parse_frontmatter()
    v.validate_frontmatter()
    unexpected = [e for e in v.errors if "Unexpected frontmatter properties" in e]
    if unexpected:
        pytest.fail(f"model-rationale reported as unexpected: {unexpected}")


# ---------------------------------------------------------------------------
# P0-2: Description word count validation
# ---------------------------------------------------------------------------


class TestDescriptionWordCount:
    """Verify minimum word count check on description field."""

    def test_short_description_fails(self, tmp_path: Path) -> None:
        content = (
            "---\nname: test-skill\ndescription: Too short\n---\n"
            "# Title\n## Triggers\n`one` `two` `three`\n"
            "## Process\nSteps.\n## Verification\n- [ ] a\n- [ ] b\n"
        )
        v = _make_skill(tmp_path, content)
        v.load_skill()
        v.parse_frontmatter()
        v.validate_frontmatter()
        assert any("too short" in e.lower() for e in v.errors), (
            f"Expected word count error, got: {v.errors}"
        )

    def test_adequate_description_passes(self, tmp_path: Path) -> None:
        content = (
            "---\nname: test-skill\n"
            "description: This is a valid description with enough words\n"
            "---\n# Title\n## Triggers\n`one` `two` `three`\n"
            "## Process\nSteps.\n## Verification\n- [ ] a\n- [ ] b\n"
        )
        v = _make_skill(tmp_path, content)
        v.load_skill()
        v.parse_frontmatter()
        v.validate_frontmatter()
        word_errors = [e for e in v.errors if "word" in e.lower()]
        assert not word_errors, f"Unexpected word count error: {word_errors}"

    def test_exactly_five_words_passes(self, tmp_path: Path) -> None:
        content = "---\nname: test-skill\ndescription: One two three four five\n---\n# Title\n"
        v = _make_skill(tmp_path, content)
        v.load_skill()
        v.parse_frontmatter()
        v.validate_frontmatter()
        word_errors = [e for e in v.errors if "word" in e.lower()]
        assert not word_errors

    def test_four_words_fails(self, tmp_path: Path) -> None:
        content = "---\nname: test-skill\ndescription: One two three four\n---\n# Title\n"
        v = _make_skill(tmp_path, content)
        v.load_skill()
        v.parse_frontmatter()
        v.validate_frontmatter()
        assert any("4 words" in e for e in v.errors)


# ---------------------------------------------------------------------------
# P0-3: Trigger phrase character validation (CWE-94)
# ---------------------------------------------------------------------------


class TestTriggerCharacterValidation:
    """Verify unsafe characters in trigger phrases are rejected."""

    def test_safe_triggers_pass(self, tmp_path: Path) -> None:
        content = (
            "---\nname: test-skill\ndescription: A valid skill for testing triggers\n---\n"
            "# Title\n## Triggers\n`run tests` `check quality` `validate code`\n"
            "## Process\nSteps.\n## Verification\n- [ ] a\n- [ ] b\n"
        )
        v = _make_skill(tmp_path, content)
        v.load_skill()
        v.parse_frontmatter()
        v.validate_triggers()
        char_errors = [e for e in v.errors if "unsafe characters" in e]
        assert not char_errors, f"Unexpected error: {char_errors}"

    def test_injection_backtick_content_rejected(self, tmp_path: Path) -> None:
        content = (
            "---\nname: test-skill\ndescription: A valid skill for testing triggers\n---\n"
            "# Title\n## Triggers\n`safe phrase` `; rm -rf /` `another safe`\n"
            "## Process\nSteps.\n## Verification\n- [ ] a\n- [ ] b\n"
        )
        v = _make_skill(tmp_path, content)
        v.load_skill()
        v.parse_frontmatter()
        v.validate_triggers()
        assert any("unsafe characters" in e for e in v.errors), (
            f"Expected unsafe character error, got: {v.errors}"
        )

    def test_shell_metacharacters_rejected(self, tmp_path: Path) -> None:
        content = (
            "---\nname: test-skill\ndescription: A valid skill for testing triggers\n---\n"
            "# Title\n## Triggers\n`run && exploit` `pipe | attack` `$(command)`\n"
            "## Process\nSteps.\n## Verification\n- [ ] a\n- [ ] b\n"
        )
        v = _make_skill(tmp_path, content)
        v.load_skill()
        v.parse_frontmatter()
        v.validate_triggers()
        assert any("unsafe characters" in e for e in v.errors)


# ---------------------------------------------------------------------------
# Trigger count threshold alignment (1-5 instead of 3-5)
# ---------------------------------------------------------------------------


class TestTriggerCountThreshold:
    """Verify trigger count accepts 1-5 range per standard alignment."""

    def test_single_trigger_passes(self, tmp_path: Path) -> None:
        content = (
            "---\nname: test-skill\ndescription: A valid skill for testing triggers\n---\n"
            "# Title\n## Triggers\n`single trigger phrase`\n"
            "## Process\nSteps.\n## Verification\n- [ ] a\n- [ ] b\n"
        )
        v = _make_skill(tmp_path, content)
        v.load_skill()
        v.parse_frontmatter()
        v.validate_triggers()
        count_errors = [e for e in v.errors if "trigger phrases" in e]
        assert not count_errors, f"Single trigger should pass: {count_errors}"

    def test_two_triggers_pass(self, tmp_path: Path) -> None:
        content = (
            "---\nname: test-skill\ndescription: A valid skill for testing triggers\n---\n"
            "# Title\n## Triggers\n`first trigger` `second trigger`\n"
            "## Process\nSteps.\n## Verification\n- [ ] a\n- [ ] b\n"
        )
        v = _make_skill(tmp_path, content)
        v.load_skill()
        v.parse_frontmatter()
        v.validate_triggers()
        count_errors = [e for e in v.errors if "trigger phrases" in e]
        assert not count_errors

    def test_five_triggers_pass(self, tmp_path: Path) -> None:
        content = (
            "---\nname: test-skill\ndescription: A valid skill for testing triggers\n---\n"
            "# Title\n## Triggers\n`a` `b` `c` `d` `e`\n"
            "## Process\nSteps.\n## Verification\n- [ ] a\n- [ ] b\n"
        )
        v = _make_skill(tmp_path, content)
        v.load_skill()
        v.parse_frontmatter()
        v.validate_triggers()
        count_errors = [e for e in v.errors if "trigger phrases" in e]
        assert not count_errors

    def test_six_triggers_fail(self, tmp_path: Path) -> None:
        content = (
            "---\nname: test-skill\ndescription: A valid skill for testing triggers\n---\n"
            "# Title\n## Triggers\n`a` `b` `c` `d` `e` `f`\n"
            "## Process\nSteps.\n## Verification\n- [ ] a\n- [ ] b\n"
        )
        v = _make_skill(tmp_path, content)
        v.load_skill()
        v.parse_frontmatter()
        v.validate_triggers()
        assert any("1-5" in e for e in v.errors)

    def test_zero_triggers_fail(self, tmp_path: Path) -> None:
        content = (
            "---\nname: test-skill\ndescription: A valid skill for testing triggers\n---\n"
            "# Title\n## Triggers\nNo backtick phrases here.\n"
            "## Process\nSteps.\n## Verification\n- [ ] a\n- [ ] b\n"
        )
        v = _make_skill(tmp_path, content)
        v.load_skill()
        v.parse_frontmatter()
        v.validate_triggers()
        assert any("1-5" in e for e in v.errors)


# ---------------------------------------------------------------------------
# size-exception frontmatter property acceptance (skill_size escape hatch)
# ---------------------------------------------------------------------------


class TestSizeExceptionProperty:
    """The `size-exception` escape hatch must pass frontmatter allow-listing.

    The blocking `scripts/validation/skill_size.py` gate requires a top-level
    `size-exception: true` to exempt a >500-line SKILL.md, so the structural
    validator must accept that key. Otherwise the two blocking gates deadlock
    and no oversized skill can be committed.
    """

    def test_size_exception_true_is_allowed(self, tmp_path: Path) -> None:
        content = (
            "---\nname: test-skill\n"
            "description: A valid skill declaring a justified size exception\n"
            "size-exception: true\n---\n"
            "# Title\n## Process\nSteps.\n## Verification\n- [ ] a\n"
        )
        v = _make_skill(tmp_path, content)
        v.load_skill()
        v.parse_frontmatter()
        v.validate_frontmatter()
        unexpected = [e for e in v.errors if "Unexpected frontmatter" in e]
        assert not unexpected, f"size-exception should be allowed, got: {v.errors}"

    def test_unknown_property_still_rejected(self, tmp_path: Path) -> None:
        content = (
            "---\nname: test-skill\n"
            "description: A valid skill with an unknown frontmatter property\n"
            "not-a-real-key: true\n---\n"
            "# Title\n## Process\nSteps.\n## Verification\n- [ ] a\n"
        )
        v = _make_skill(tmp_path, content)
        v.load_skill()
        v.parse_frontmatter()
        v.validate_frontmatter()
        assert any("Unexpected frontmatter" in e for e in v.errors), (
            f"unknown key must still be rejected, got: {v.errors}"
        )


# ---------------------------------------------------------------------------
# Issue #3233: repo-wide latent trigger-phrase detection (decoupled from staging)
# ---------------------------------------------------------------------------

_REPO_ROOT = Path(__file__).resolve().parents[1]


def _trigger_safety_errors(errors: list[str]) -> list[str]:
    """Filter validator errors down to the trigger-phrase safe-character check.

    Isolating this one check keeps the repo-wide guard scoped to issue #3233 and
    immune to unrelated latent failures (a missing Process section, a bad
    frontmatter field) in other shipped skills.
    """
    return [e for e in errors if "unsafe characters" in e]


def _iter_canonical_skill_dirs() -> list[Path]:
    """Every shipped canonical skill directory (``.claude/skills/*/``).

    SkillValidator._find_skill_md accepts both ``SKILL.md`` and ``skill.md``, and
    the glob is case-sensitive on Linux and macOS, so a lowercase-named skill
    would be silently skipped by an uppercase-only glob. Match both names and
    dedupe by parent directory so the repo-wide claim actually covers every
    shipped skill.
    """
    base = _REPO_ROOT / ".claude" / "skills"
    dirs: set[Path] = set()
    for name in ("SKILL.md", "skill.md"):
        dirs.update(p.parent for p in base.glob(f"*/{name}"))
    return sorted(dirs)


def _scan_skill_dir(skill_dir: Path) -> list[str]:
    """Return offender messages for one skill dir, empty when it is clean.

    The caller must have chdir'd to an ancestor of ``skill_dir`` first, because
    SkillValidator's CWE-22 guard rejects paths outside the current working
    directory. A load failure (unreadable or missing SKILL.md) is reported as an
    offender rather than filtered away, so a file that was never scanned cannot
    let the repo-wide guarantee pass hollow.
    """
    validator: _ValidatorLike = SkillValidator(str(skill_dir))
    if not validator.load_skill():
        return [e for e in validator.errors if "read" in e.lower() or "not found" in e.lower()] or [
            "load_skill() returned False"
        ]
    validator.validate_triggers()
    return _trigger_safety_errors(validator.errors)


class TestTriggerPhraseRepoWideGuard:
    """Issue #3233: surface latent trigger-phrase violations repo-wide.

    The pre-commit hook runs SkillForge validation only on *staged* SKILL.md
    files, so a pre-existing unsafe trigger phrase stays latent until the file
    is next staged for an unrelated reason, then blocks that unrelated commit
    (the same class as the mypy latent-error pattern, #2949). This guard scans
    every shipped skill on every test run, so a violation surfaces as its own
    failure naming the offending file, decoupled from whoever next stages it.
    """

    def test_no_latent_trigger_phrase_violations_repo_wide(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Positive: no shipped skill carries an unsafe trigger phrase today."""
        skill_dirs = _iter_canonical_skill_dirs()
        assert skill_dirs, "No canonical skills found; the glob or path is wrong"
        # monkeypatch.chdir auto-restores cwd on teardown, which is safer than a
        # bare os.chdir under parallel runners (pytest-xdist). The chdir is
        # required by SkillValidator's CWE-22 guard, which only accepts paths
        # under the current working directory.
        monkeypatch.chdir(_REPO_ROOT)
        offenders: dict[str, list[str]] = {}
        for skill_dir in skill_dirs:
            msgs = _scan_skill_dir(skill_dir)
            if msgs:
                offenders[skill_dir.relative_to(_REPO_ROOT).as_posix()] = msgs
        assert not offenders, (
            "Latent SkillForge trigger-phrase violations found repo-wide "
            "(issue #3233). Each file below has an unsafe trigger phrase that "
            "would block the next unrelated commit that stages it:\n"
            + "\n".join(f"  {name}: {'; '.join(msgs)}" for name, msgs in offenders.items())
        )

    def test_guard_detects_injected_unsafe_trigger(self, tmp_path: Path) -> None:
        """Negative: the guard's check flags a bracketed trigger phrase.

        Proves the repo-wide assertion is not hollow: the same check it relies
        on catches the exact defect from the #3233 reproduction (a ``[marker]``
        trigger), which the safe_pattern allow-list rejects.
        """
        content = (
            "---\nname: test-skill\ndescription: A valid skill for testing triggers\n---\n"
            "# Title\n## Triggers\n`what does [skip-drift-check] do` `safe phrase`\n"
            "## Process\nSteps.\n## Verification\n- [ ] a\n- [ ] b\n"
        )
        v = _make_skill(tmp_path, content)
        v.load_skill()
        v.validate_triggers()
        assert _trigger_safety_errors(v.errors), (
            f"Guard failed to flag a bracketed trigger; errors: {v.errors}"
        )

    def test_guard_ignores_other_latent_failures(self, tmp_path: Path) -> None:
        """Edge: a skill invalid for unrelated reasons but with safe triggers is not flagged.

        The guard isolates the trigger-safety concern, so a skill missing its
        Process/Verification sections does not trip the repo-wide trigger-phrase
        guard as long as its trigger phrases use allow-listed characters. This is
        what lets the guard run across every shipped skill without coupling to
        their other latent state.
        """
        content = (
            "---\nname: test-skill\ndescription: A valid skill for testing triggers\n---\n"
            "# Title\n## Triggers\n`run tests` `check {template}` `ref #123`\n"
            # Deliberately no Process or Verification section.
        )
        v = _make_skill(tmp_path, content)
        v.load_skill()
        v.validate_triggers()
        assert not _trigger_safety_errors(v.errors), (
            f"Guard wrongly flagged safe triggers: {v.errors}"
        )

    def test_scan_reports_unreadable_skill(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Edge: a skill dir whose SKILL.md cannot be loaded is reported, not skipped.

        Without this, a file that ``load_skill()`` fails to read would have its
        error filtered out by ``_trigger_safety_errors`` and the repo-wide guard
        would pass while never scanning that skill. ``_scan_skill_dir`` treats the
        load failure as an offender so the "repo-wide scanned" claim stays honest.
        """
        skill_dir = tmp_path / "broken-skill"
        skill_dir.mkdir()
        # No SKILL.md written: _find_skill_md defaults to <dir>/SKILL.md, which
        # does not exist, so load_skill() returns False.
        monkeypatch.chdir(tmp_path)
        msgs = _scan_skill_dir(skill_dir)
        assert msgs, "A skill dir with no readable SKILL.md must be reported as an offender"
        assert any("not found" in m.lower() or "returned False" in m for m in msgs), (
            f"Offender message should name the load failure, got: {msgs}"
        )


# ---------------------------------------------------------------------------
# Name must equal the containing directory name (Refs #4812)
# ---------------------------------------------------------------------------


class TestNameMatchesDirectory:
    """Verify frontmatter name must equal the skill's directory name."""

    _MISMATCH = "must match its directory name"

    @staticmethod
    def _validator_for(tmp_path: Path, dir_name: str, skill_name: str) -> _ValidatorLike:
        skill_dir = tmp_path / dir_name
        skill_dir.mkdir()
        content = (
            f"---\nname: {skill_name}\n"
            "description: This is a valid description with enough words here\n"
            "---\n# Title\n## Triggers\n`one` `two` `three`\n"
            "## Process\nSteps.\n## Verification\n- [ ] a\n- [ ] b\n"
        )
        (skill_dir / "SKILL.md").write_text(content, encoding="utf-8")
        orig = os.getcwd()
        os.chdir(tmp_path)
        try:
            validator: _ValidatorLike = SkillValidator(str(skill_dir))
        finally:
            os.chdir(orig)
        return validator

    def test_name_equal_to_directory_passes(self, tmp_path: Path) -> None:
        v = self._validator_for(tmp_path, "skillforge", "skillforge")
        v.load_skill()
        v.parse_frontmatter()
        v.validate_frontmatter()
        errs = [e for e in v.errors if self._MISMATCH in e]
        assert not errs, f"Unexpected directory-name error: {errs}"

    def test_name_differs_from_directory_fails(self, tmp_path: Path) -> None:
        v = self._validator_for(tmp_path, "skillforge", "other-name")
        v.load_skill()
        v.parse_frontmatter()
        v.validate_frontmatter()
        assert any(self._MISMATCH in e for e in v.errors), (
            f"Expected directory-name mismatch error, got: {v.errors}"
        )

    def test_case_mismatch_fails(self, tmp_path: Path) -> None:
        # The exact #4812 defect: a capitalized directory holding a lowercase
        # name. The guard must fire on the case difference alone.
        v = self._validator_for(tmp_path, "SkillForge", "skillforge")
        v.load_skill()
        v.parse_frontmatter()
        v.validate_frontmatter()
        assert any(self._MISMATCH in e for e in v.errors), (
            f"Expected directory-name mismatch error, got: {v.errors}"
        )

    def test_shipped_corpus_has_no_name_directory_mismatch(self) -> None:
        # Corpus guard: synthetic cases prove the validator, this proves the
        # wiring to the committed skills. Renaming a real skill directory or
        # editing its frontmatter name to disagree with the directory must fail
        # CI here, not pass green as the synthetic tests would. Scans both the
        # canonical and Copilot mirror roots. Refs #4812.
        repo_root = Path(__file__).resolve().parents[1]
        roots = [
            repo_root / ".claude" / "skills",
            repo_root / "src" / "copilot-cli" / "skills",
        ]
        offenders: list[str] = []
        scanned = 0
        orig = os.getcwd()
        os.chdir(repo_root)
        try:
            for root in roots:
                if not root.is_dir():
                    continue
                for skill_md in sorted(root.glob("*/SKILL.md")):
                    skill_dir = skill_md.parent
                    scanned += 1
                    v: _ValidatorLike = SkillValidator(str(skill_dir))
                    v.load_skill()
                    v.parse_frontmatter()
                    v.validate_frontmatter()
                    offenders.extend(
                        f"{skill_dir.relative_to(repo_root)}: {e}"
                        for e in v.errors
                        if self._MISMATCH in e
                    )
        finally:
            os.chdir(orig)
        assert scanned > 0, "No shipped skills scanned; corpus guard did nothing"
        assert not offenders, (
            "Shipped skills whose frontmatter name does not equal their "
            f"directory name: {offenders}"
        )
