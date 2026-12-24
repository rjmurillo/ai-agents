"""Skill references in a repository that uses the installed plugin (issue #8069).

A consumer document may name a skill that only the installed plugin ships. The
end-to-end tests run a copied ``scan.py`` as ``__main__`` from the consumer
checkout with no plugin-root variable set, which is how the issue ran it.
"""

from __future__ import annotations

import json
import runpy
import shutil
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from tests.build_scripts.orphan_test_helpers import symlink_or_skip
from tests.lib.expectations import expect, expect_equal
from tests.skills.claude_skills_import import import_skill_script

_SCRIPTS = Path(__file__).resolve().parents[2] / "src/claude/skills/orphan-ref-validator/scripts"
_SIBLING_MODULES = ("counts", "envelope", "filters", "patterns", "walking")
_scan = import_skill_script(
    ".claude/skills/orphan-ref-validator/scripts/scan.py", "orphan_ref_scan_plugin_skills"
)

# The wrapped sentence from the consumer document named in issue #8069.
ISSUE_TEXT = (
    "Example: `agent-stylebooks` retired on 2026-11-28 because project-toolkit's\n"
    "`technical-writing` skill now carries all 16 stylebooks.\n"
)
SCRIPT_TEXT = "Run `scripts/real.py` in the `technical-writing` skill.\n"


def add_skill(catalog: Path, name: str) -> None:
    (catalog / name).mkdir(parents=True)
    (catalog / name / "SKILL.md").write_text("# stub\n", encoding="utf-8")


def add_script(catalog: Path) -> None:
    script = catalog / "technical-writing" / "scripts" / "real.py"
    script.parent.mkdir()
    script.write_text("", encoding="utf-8")


@pytest.fixture
def consumer(tmp_path: Path) -> Path:
    repo = tmp_path / "consumer"
    (repo / ".git").mkdir(parents=True)
    (repo / "docs").mkdir()
    add_skill(_scan.skills_dir(repo), "local-skill")
    return repo


@pytest.fixture
def installed(tmp_path: Path) -> Path:
    catalog = tmp_path / "installed-plugins" / "project-toolkit" / "skills"
    add_skill(catalog, "orphan-ref-validator")
    add_skill(catalog, "technical-writing")
    shutil.copytree(
        _SCRIPTS,
        catalog / "orphan-ref-validator" / "scripts",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    return catalog


@pytest.fixture
def run(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]):
    def run_installed(catalog: Path, repo: Path, text: str):
        """Scan ``text`` with the installed copy, as (exit code, [(name, line, severity)])."""
        (repo / "docs" / "x.md").write_text(text, encoding="utf-8")
        monkeypatch.chdir(repo)
        monkeypatch.delenv("CLAUDE_PLUGIN_ROOT", raising=False)
        monkeypatch.delenv("COPILOT_PLUGIN_ROOT", raising=False)
        script = catalog / "orphan-ref-validator" / "scripts" / "scan.py"
        with (
            patch.dict(sys.modules),
            patch.object(sys, "path", list(sys.path)),
            patch.object(sys, "argv", [str(script), "--targets", "docs/x.md"]),
        ):
            for name in _SIBLING_MODULES:
                sys.modules.pop(name, None)
            with pytest.raises(SystemExit) as stop:
                runpy.run_path(str(script), run_name="__main__")
        body = capsys.readouterr().out.partition("\nVERDICT:")[0]
        found = json.loads(body)["Data"]["findings"]
        return stop.value.code, [(f["referenced_entity"], f["line"], f["severity"]) for f in found]

    return run_installed


@pytest.mark.parametrize(
    "text",
    [
        pytest.param(ISSUE_TEXT, id="issue-8069"),
        pytest.param("Use the `technical-writing` skill.\n", id="uncredited-plugin-skill"),
        pytest.param("Use the `local-skill` skill.\n", id="local-skill"),
    ],
)
def test_known_skill_resolves(run, installed, consumer, text) -> None:
    expect_equal(run(installed, consumer, text), (0, []))


def test_credited_skill_absent_from_the_install_is_unverified(run, installed, consumer) -> None:
    text = "Read project-toolkit's\n`gone-skill` skill first.\n"
    expect_equal(run(installed, consumer, text), (0, [("gone-skill", 2, "warn")]))


@pytest.mark.parametrize("name", ["gone-skill", "doc-sync", "incoherence"])
def test_missing_local_skill_stays_critical(run, installed, consumer, name) -> None:
    text = f"Use the `{name}` skill.\n"
    expect_equal(run(installed, consumer, text), (1, [(name, 1, "critical")]))


def test_stale_install_does_not_hide_a_deletion_in_the_owning_repo(
    run, installed, consumer
) -> None:
    add_skill(_scan.skills_dir(consumer), "orphan-ref-validator")
    expect_equal(run(installed, consumer, ISSUE_TEXT), (1, [("technical-writing", 2, "critical")]))


def test_consumer_without_a_catalog(run, installed, tmp_path) -> None:
    repo = tmp_path / "bare"
    (repo / ".git").mkdir(parents=True)
    (repo / "docs").mkdir()
    text = "Use the `technical-writing` skill.\nUse the `gone-skill` skill.\n"
    expect_equal(run(installed, repo, text), (0, [("gone-skill", 2, "warn")]))


def test_script_in_a_plugin_skill_resolves(run, installed, consumer) -> None:
    add_script(installed)
    text = (
        SCRIPT_TEXT
        + "Run `scripts/gone.py` in the `technical-writing` skill.\n"
        + "Run `scripts/real.py` in project-toolkit's `technical-writing` skill.\n"
    )
    expect_equal(run(installed, consumer, text), (1, [("scripts/gone.py", 2, "critical")]))


def test_plugin_does_not_hide_a_script_lost_from_a_local_skill(run, installed, consumer) -> None:
    add_script(installed)
    add_skill(_scan.skills_dir(consumer), "technical-writing")
    expect_equal(run(installed, consumer, SCRIPT_TEXT), (1, [("scripts/real.py", 1, "critical")]))


def test_leftover_local_directory_does_not_block_the_plugin(run, installed, consumer) -> None:
    add_script(installed)
    (_scan.skills_dir(consumer) / "technical-writing" / "__pycache__").mkdir(parents=True)
    expect_equal(run(installed, consumer, SCRIPT_TEXT), (0, []))


def test_catalog_directory_may_have_any_name(run, installed, consumer, tmp_path) -> None:
    custom = tmp_path / "workspace" / "custom-skills"
    shutil.copytree(installed, custom)
    expect_equal(run(custom, consumer, ISSUE_TEXT), (0, []))


def test_sibling_packs_resolve(run, installed, consumer, tmp_path) -> None:
    plugins = tmp_path / "hermes-plugins"
    delivery = plugins / "project-toolkit-delivery" / "skills"
    shutil.copytree(installed, delivery, ignore=shutil.ignore_patterns("technical-writing"))
    add_skill(plugins / "project-toolkit-quality" / "skills", "technical-writing")
    add_skill(plugins / "other-plugin" / "skills", "other-skill")
    expect_equal(run(delivery, consumer, ISSUE_TEXT), (0, []))
    expect_equal(
        run(delivery, consumer, "Use the `other-skill` skill.\n"),
        (1, [("other-skill", 1, "critical")]),
    )


def test_symlinked_skill_directory_uses_the_real_catalog(
    run, installed, consumer, tmp_path
) -> None:
    links = tmp_path / "links"
    links.mkdir()
    symlink_or_skip(
        links / "orphan-ref-validator",
        installed / "orphan-ref-validator",
        target_is_directory=True,
    )
    expect_equal(run(links, consumer, ISSUE_TEXT), (0, []))


def test_enumerate_lists_only_directories_with_a_skill_file(installed, consumer) -> None:
    (installed / "partial").mkdir()
    script = installed / "orphan-ref-validator" / "scripts" / "counts.py"
    expect_equal(
        _scan.enumerate_plugin_skills(consumer, script),
        {name: installed / name for name in ("orphan-ref-validator", "technical-writing")},
    )


def test_unreadable_pack_is_skipped_with_a_warning(
    installed, consumer, tmp_path, monkeypatch, caplog
) -> None:
    delivery = tmp_path / "packs" / "project-toolkit-delivery" / "skills"
    shutil.copytree(installed, delivery)
    locked = tmp_path / "packs" / "project-toolkit-quality" / "skills"
    add_skill(locked, "locked-skill")
    real_iterdir = Path.iterdir

    def iterdir(self: Path):
        if self == locked:
            raise PermissionError(13, "denied", str(self))
        return real_iterdir(self)

    monkeypatch.setattr(Path, "iterdir", iterdir)
    found = _scan.enumerate_plugin_skills(
        consumer, delivery / "orphan-ref-validator" / "scripts" / "counts.py"
    )
    expect_equal(sorted(found), ["orphan-ref-validator", "technical-writing"])
    expect(str(locked) in caplog.text, "the skipped pack is not named in the log")


@pytest.mark.parametrize("parent", ["bin", "orphan-ref-validator"])
def test_no_plugin_catalog_when_the_script_is_not_in_a_skill(consumer, tmp_path, parent) -> None:
    script = tmp_path / parent / "scripts" / "counts.py"
    expect_equal(_scan.enumerate_plugin_skills(consumer, script), None)


def test_scan_of_a_bare_path_uses_the_local_catalog_alone(consumer) -> None:
    (consumer / "docs" / "x.md").write_text(ISSUE_TEXT, encoding="utf-8")
    expect_equal(_scan.scan([Path("docs")], consumer).verdict, "CRITICAL_FAIL")


@pytest.mark.parametrize(
    "text",
    [
        "project-toolkit's `a-b` skill",
        "The project-toolkit plugin's `a-b` skill",
        "`project-toolkit`'s `a-b` skill",
        "project-toolkit-delivery's `a-b` skill",
        "Project-Toolkit\u2019s `a-b` skill",
        "the project-toolkit skill `a-b`",
        "`a-b` from the project-toolkit plugin",
        "the `a-b` skill in project-toolkit",
        "the `a-b` skill\nfrom project-toolkit",
        "project-toolkit's\n`a-b` skill",
        "> project-toolkit's\n> `a-b` skill",
    ],
)
def test_credit_to_the_plugin(text) -> None:
    lines = text.splitlines()
    lineno = next(n for n, line in enumerate(lines, start=1) if "`a-b`" in line)
    expect(_scan.is_plugin_attributed(lines, lineno, "a-b"), "the credit was missed")


@pytest.mark.parametrize(
    ("text", "lineno"),
    [
        # A plugin name that is not bound to the token is not a credit.
        ("# Moving off project-toolkit\n`a-b` skill replaces it.", 2),
        ("## Moving off the project-toolkit plugin\n`a-b` skill replaces it.", 2),
        ("project-toolkit ships many. Use the `a-b` skill", 1),
        ("project-toolkit's `c-d` skill and the `a-b` skill", 1),
        ("my-project-toolkit's `a-b` skill", 1),
        ("another plugin's `a-b` skill", 1),
        # A credited mention on the next line does not cover this line's mention.
        ("the `a-b` skill\nproject-toolkit's `a-b` skill", 1),
    ],
)
def test_no_credit_to_the_plugin(text, lineno) -> None:
    credited = _scan.is_plugin_attributed(text.splitlines(), lineno, "a-b")
    expect(not credited, "an unrelated plugin name was read as a credit")
