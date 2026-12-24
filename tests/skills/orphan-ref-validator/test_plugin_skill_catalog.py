"""Skill references in a repository that uses the installed plugin (issue #8069).

A consumer document may name a skill that only the installed plugin ships. The
end-to-end tests run a copied plugin tree as a subprocess from the consumer
checkout with no plugin-root variable set, which is how the issue ran it.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

_SCRIPT_DIR = (
    Path(__file__).resolve().parents[3] / ".claude" / "skills" / "orphan-ref-validator" / "scripts"
)
sys.path.insert(0, str(_SCRIPT_DIR))
_spec = importlib.util.spec_from_file_location(
    "_orphan_ref_validator_scan_plugin", _SCRIPT_DIR / "scan.py"
)
assert _spec is not None and _spec.loader is not None
_scan = importlib.util.module_from_spec(_spec)
sys.modules["_orphan_ref_validator_scan_plugin"] = _scan
_spec.loader.exec_module(_scan)

enumerate_plugin_skills = _scan.enumerate_plugin_skills
is_plugin_attributed = _scan.is_plugin_attributed
scan = _scan.scan

# The wrapped sentence from the consumer document named in issue #8069.
ISSUE_TEXT = (
    "Example: `agent-stylebooks` retired on 2026-11-28 because project-toolkit's\n"
    "`technical-writing` skill now carries all 16 stylebooks.\n"
)


def add_skill(catalog: Path, name: str) -> None:
    (catalog / name).mkdir(parents=True)
    (catalog / name / "SKILL.md").write_text("# stub\n", encoding="utf-8")


def link_or_skip(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"this platform cannot create a symlink: {exc}")


@pytest.fixture
def consumer(tmp_path: Path) -> Path:
    """A repository with its own skill catalog and no plugin skills in it."""
    repo = tmp_path / "consumer"
    (repo / ".git").mkdir(parents=True)
    (repo / "docs").mkdir()
    add_skill(_scan.skills_dir(repo), "local-skill")
    return repo


@pytest.fixture
def installed(tmp_path: Path) -> Path:
    """An installed plugin's skill catalog holding this scanner and one other skill."""
    catalog = tmp_path / "installed-plugins" / "project-toolkit" / "skills"
    add_skill(catalog, "orphan-ref-validator")
    add_skill(catalog, "technical-writing")
    shutil.copytree(
        _SCRIPT_DIR,
        catalog / "orphan-ref-validator" / "scripts",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    return catalog


def run_installed(installed: Path, repo: Path, text: str) -> tuple[int, dict[str, Any]]:
    (repo / "docs" / "x.md").write_text(text, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.endswith("_PLUGIN_ROOT")}
    done = subprocess.run(
        [
            sys.executable,
            str(installed / "orphan-ref-validator" / "scripts" / "scan.py"),
            "--targets",
            "docs/x.md",
        ],
        cwd=repo,
        env=env,
        capture_output=True,
        encoding="utf-8",
        timeout=60,
    )
    body, _, _ = done.stdout.partition("\nVERDICT:")
    return done.returncode, json.loads(body)["Data"]


class TestInstalledScannerInConsumer:
    def test_issue_8069_plugin_skill_resolves(self, installed, consumer):
        code, data = run_installed(installed, consumer, ISSUE_TEXT)
        assert (code, data["verdict"], data["findings"]) == (0, "PASS", [])

    def test_uncredited_plugin_skill_resolves(self, installed, consumer):
        code, data = run_installed(installed, consumer, "Use the `technical-writing` skill.\n")
        assert (code, data["findings"]) == (0, [])

    def test_local_skill_still_resolves(self, installed, consumer):
        code, data = run_installed(installed, consumer, "Use the `local-skill` skill.\n")
        assert (code, data["findings"]) == (0, [])

    def test_credited_skill_absent_from_install_is_unverified(self, installed, consumer):
        text = "Read project-toolkit's\n`gone-skill` skill first.\n"
        code, data = run_installed(installed, consumer, text)
        assert (code, data["verdict"]) == (0, "WARN")
        [finding] = data["findings"]
        assert (finding["kind"], finding["severity"], finding["line"]) == ("skill_name", "warn", 2)
        assert "unverified" in finding["recommendation"]

    @pytest.mark.parametrize("name", ["gone-skill", "doc-sync", "incoherence"])
    def test_missing_local_skill_stays_critical(self, installed, consumer, name):
        code, data = run_installed(installed, consumer, f"Use the `{name}` skill.\n")
        assert (code, data["verdict"]) == (1, "CRITICAL_FAIL")
        [finding] = data["findings"]
        assert (finding["referenced_entity"], finding["severity"]) == (name, "critical")

    def test_stale_install_does_not_hide_a_deletion_in_the_owning_repo(self, installed, consumer):
        add_skill(_scan.skills_dir(consumer), "orphan-ref-validator")
        code, data = run_installed(installed, consumer, ISSUE_TEXT)
        assert code == 1
        assert [f["severity"] for f in data["findings"]] == ["critical"]

    def test_consumer_without_a_catalog(self, installed, tmp_path):
        repo = tmp_path / "bare"
        (repo / ".git").mkdir(parents=True)
        (repo / "docs").mkdir()
        text = "Use the `technical-writing` skill.\nUse the `gone-skill` skill.\n"
        code, data = run_installed(installed, repo, text)
        assert code == 0
        assert [(f["referenced_entity"], f["severity"]) for f in data["findings"]] == [
            ("gone-skill", "warn")
        ]

    def test_script_in_a_plugin_skill_resolves(self, installed, consumer):
        script = installed / "technical-writing" / "scripts" / "real.py"
        script.parent.mkdir()
        script.write_text("", encoding="utf-8")
        text = (
            "Run `scripts/real.py` in the `technical-writing` skill.\n"
            "Run `scripts/gone.py` in the `technical-writing` skill.\n"
            "Run `scripts/real.py` in project-toolkit's `technical-writing` skill.\n"
        )
        code, data = run_installed(installed, consumer, text)
        assert code == 1
        assert [(f["kind"], f["line"]) for f in data["findings"]] == [("script_path", 2)]

    def test_plugin_does_not_hide_a_script_lost_from_a_local_skill(self, installed, consumer):
        add_skill(_scan.skills_dir(consumer), "technical-writing")
        script = installed / "technical-writing" / "scripts" / "real.py"
        script.parent.mkdir()
        script.write_text("", encoding="utf-8")
        text = "Run `scripts/real.py` in the `technical-writing` skill.\n"
        code, data = run_installed(installed, consumer, text)
        assert (code, [f["kind"] for f in data["findings"]]) == (1, ["script_path"])

    def test_leftover_local_directory_does_not_block_the_plugin(self, installed, consumer):
        (_scan.skills_dir(consumer) / "technical-writing" / "__pycache__").mkdir(parents=True)
        script = installed / "technical-writing" / "scripts" / "real.py"
        script.parent.mkdir()
        script.write_text("", encoding="utf-8")
        text = "Run `scripts/real.py` in the `technical-writing` skill.\n"
        code, data = run_installed(installed, consumer, text)
        assert (code, data["findings"]) == (0, [])

    def test_catalog_directory_may_have_any_name(self, installed, consumer, tmp_path):
        custom = tmp_path / "workspace" / "custom-skills"
        shutil.copytree(installed, custom)
        code, data = run_installed(custom, consumer, ISSUE_TEXT)
        assert (code, data["findings"]) == (0, [])

    def test_sibling_packs_resolve(self, installed, consumer, tmp_path):
        plugins = tmp_path / "hermes-plugins"
        delivery = plugins / "project-toolkit-delivery" / "skills"
        shutil.copytree(installed, delivery)
        shutil.rmtree(delivery / "technical-writing")
        add_skill(plugins / "project-toolkit-quality" / "skills", "technical-writing")
        add_skill(plugins / "other-plugin" / "skills", "other-skill")
        code, data = run_installed(delivery, consumer, ISSUE_TEXT)
        assert (code, data["findings"]) == (0, [])
        code, data = run_installed(delivery, consumer, "Use the `other-skill` skill.\n")
        assert (code, [f["severity"] for f in data["findings"]]) == (1, ["critical"])

    def test_symlinked_skill_directory_uses_the_real_catalog(self, installed, consumer, tmp_path):
        links = tmp_path / "links"
        links.mkdir()
        link_or_skip(links / "orphan-ref-validator", installed / "orphan-ref-validator")
        code, data = run_installed(links, consumer, ISSUE_TEXT)
        assert (code, data["findings"]) == (0, [])


class TestEnumeratePluginSkills:
    def test_lists_only_directories_with_a_skill_file(self, installed, consumer):
        (installed / "partial").mkdir()
        script = installed / "orphan-ref-validator" / "scripts" / "counts.py"
        assert enumerate_plugin_skills(consumer, script) == {
            name: installed / name for name in ("orphan-ref-validator", "technical-writing")
        }

    def test_unreadable_pack_is_skipped_with_a_warning(
        self, installed, consumer, tmp_path, monkeypatch, caplog
    ):
        plugins = tmp_path / "packs"
        delivery = plugins / "project-toolkit-delivery" / "skills"
        shutil.copytree(installed, delivery)
        locked = plugins / "project-toolkit-quality" / "skills"
        add_skill(locked, "locked-skill")
        real_iterdir = Path.iterdir

        def iterdir(self):
            if self == locked:
                raise PermissionError(13, "denied", str(self))
            return real_iterdir(self)

        monkeypatch.setattr(Path, "iterdir", iterdir)
        script = delivery / "orphan-ref-validator" / "scripts" / "counts.py"
        found = enumerate_plugin_skills(consumer, script)
        assert set(found) == {"orphan-ref-validator", "technical-writing"}
        assert str(locked) in caplog.text

    def test_none_when_script_is_not_in_a_catalog(self, consumer, tmp_path):
        assert enumerate_plugin_skills(consumer, tmp_path / "bin" / "scripts" / "x.py") is None

    def test_none_when_script_directory_has_no_skill_file(self, consumer, tmp_path):
        script = tmp_path / "orphan-ref-validator" / "scripts" / "counts.py"
        assert enumerate_plugin_skills(consumer, script) is None


def test_scan_ignores_the_installed_catalog_unless_given_one(consumer):
    (consumer / "docs" / "x.md").write_text(ISSUE_TEXT, encoding="utf-8")
    assert scan([Path("docs")], consumer).verdict == "CRITICAL_FAIL"
    given = scan([Path("docs")], consumer, plugin_skills={"technical-writing": consumer})
    assert given.verdict == "PASS"


@pytest.mark.parametrize(
    ("text", "lineno", "expected"),
    [
        ("project-toolkit's `a-b` skill", 1, True),
        ("The project-toolkit plugin's `a-b` skill", 1, True),
        ("`project-toolkit`'s `a-b` skill", 1, True),
        ("project-toolkit-delivery's `a-b` skill", 1, True),
        ("project-toolkit's\n`a-b` skill", 2, True),
        ("the `a-b` skill from the project-toolkit plugin", 1, True),
        ("the `a-b` skill\nfrom project-toolkit", 1, True),
        ("Project-Toolkit\u2019s `a-b` skill", 1, True),
        ("the project-toolkit skill `a-b`", 1, True),
        ("`a-b` from the project-toolkit plugin", 1, True),
        ("the `a-b` skill in project-toolkit", 1, True),
        ("> project-toolkit's\n> `a-b` skill", 2, True),
        # A bare plugin name before the token is not a credit.
        ("# Moving off project-toolkit\n`a-b` skill replaces it.", 2, False),
        ("## Moving off the project-toolkit plugin\n`a-b` skill replaces it.", 2, False),
        # The owner is on the line, but it does not own this token.
        ("project-toolkit ships many. Use the `a-b` skill", 1, False),
        ("project-toolkit's `c-d` skill and the `a-b` skill", 1, False),
        ("my-project-toolkit's `a-b` skill", 1, False),
        ("another plugin's `a-b` skill", 1, False),
        # A credited mention on the next line does not cover this line's mention.
        ("the `a-b` skill\nproject-toolkit's `a-b` skill", 1, False),
        ("project-toolkit's `a-b` skill", 0, False),
        ("project-toolkit's `a-b` skill", 2, False),
    ],
)
def test_is_plugin_attributed(text, lineno, expected):
    assert is_plugin_attributed(text.splitlines(), lineno, "a-b") is expected
